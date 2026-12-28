"""Configured native Gemini provider; no fabricated model or vector fallback."""
import os
from functools import lru_cache
from google import genai
from google.genai import types

def embedding_model():
    provider=os.getenv("EMBEDDING_PROVIDER","gemini")
    if provider=="local_cpu" and os.getenv("LOCAL_EMBEDDING_MODEL"):
        return "fastembed:"+os.environ["LOCAL_EMBEDDING_MODEL"]
    if provider=="gemini" and os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_EMBEDDING_MODEL"):
        return "gemini:"+os.environ["GEMINI_EMBEDDING_MODEL"]
    return None

def model_config():
    return {"chat":bool(os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_MODEL")),"embedding":bool(embedding_model()),"vision":bool(os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_VISION_MODEL"))}

@lru_cache(maxsize=1)
def local_embedder(model):
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    os.environ["DO_NOT_TRACK"]="1"
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    from fastembed import TextEmbedding
    return TextEmbedding(model_name=model,cache_dir=os.getenv("VHIN_EMBEDDING_CACHE","/tmp/vhin-embeddings"),threads=2)


@lru_cache(maxsize=1)
def client():
    key=os.getenv("GEMINI_API_KEY")
    if not key: raise RuntimeError("Set GEMINI_API_KEY and model names in .env")
    return genai.Client(api_key=key,http_options=types.HttpOptions(timeout=45000))

def embed(text,query=False):
    configured=embedding_model()
    if not configured: raise RuntimeError("Embedding model is not configured")
    kind,model=configured.split(":",1)
    if kind=="fastembed":
        e=local_embedder(model);values=next(e.query_embed([text[:8000]]) if query else e.passage_embed([text[:8000]]))
        return values.tolist()
    # Task type is optional; use a consistent model coordinate space.
    cfg=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT")
    res=client().models.embed_content(model=model,contents=text[:16000],config=cfg)
    if not res.embeddings or not res.embeddings[0].values: raise RuntimeError("Provider returned no embedding")
    return res.embeddings[0].values
