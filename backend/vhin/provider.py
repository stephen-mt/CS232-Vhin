"""Configured native Gemini provider; no fabricated model or vector fallback."""
import os
from functools import lru_cache
from google import genai
from google.genai import types

def model_config():
    return {"chat":bool(os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_MODEL")),"embedding":bool(os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_EMBEDDING_MODEL")),"vision":bool(os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_VISION_MODEL"))}

@lru_cache(maxsize=1)
def client():
    key=os.getenv("GEMINI_API_KEY")
    if not key: raise RuntimeError("Set GEMINI_API_KEY and model names in .env")
    return genai.Client(api_key=key,http_options=types.HttpOptions(timeout=45000))

def embed(text,query=False):
    model=os.getenv("GEMINI_EMBEDDING_MODEL")
    if not model: raise RuntimeError("Embedding model is not configured")
    # Task type is optional; use a consistent model coordinate space.
    cfg=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT")
    res=client().models.embed_content(model=model,contents=text[:16000],config=cfg)
    if not res.embeddings or not res.embeddings[0].values: raise RuntimeError("Provider returned no embedding")
    return res.embeddings[0].values
