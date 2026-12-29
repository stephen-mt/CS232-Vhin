"""Native document-image retrieval: local ColModernVBert and exact MaxSim.

Page vectors retain individual token embeddings instead of averaging pixels or
searching generated captions. The index stores only actual raster assets.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import threading
from functools import lru_cache

import numpy as np

MODEL = "ModernVBERT/colmodernvbert-hf"
PAGE_KIND = "page_image"
FORMAT = "native-maxsim-fp16-v1"
LARGE_MODEL = "vidore/colqwen2-v1.0-hf"
MIMES = ("application/pdf", "image/png", "image/jpeg")


def enabled():
    return os.getenv("VHIN_NATIVE_VISUAL", "off") == "on"


def asset_path(root, relative):
    root = Path(root).resolve()
    p = (root / relative).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError("Visual evidence asset unavailable")
    return p


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def matrix(value):
    arr = np.asarray(value, dtype=np.float32)
    if arr.ndim != 2 or not 1 <= arr.shape[0] <= 8192 or not 1 <= arr.shape[1] <= 512:
        raise ValueError("Invalid visual embedding shape")
    if not np.isfinite(arr).all():
        raise ValueError("Non-finite visual embedding")
    norms = np.linalg.norm(arr, axis=1)
    if np.any(norms <= 1e-8):
        raise ValueError("Empty or padded visual token")
    return np.ascontiguousarray(arr / norms[:, None])


def maxsim(query, passage):
    """Exact token-wise MaxSim; mean is rank-equivalent to the usual sum."""
    q, p = matrix(query), matrix(passage)
    if q.shape[1] != p.shape[1]:
        raise ValueError("Incompatible visual embeddings")
    best = np.full(q.shape[0], -np.inf, dtype=np.float32)
    # Bound the temporary similarity matrix even for long pages.
    for start in range(0, len(p), 256):
        best = np.maximum(best, (q @ p[start:start+256].T).max(axis=1))
    return float(best.mean())


class NativeEncoder:
    """Official Transformers implementation; no remote Python code or API key."""
    def __init__(self):
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        os.environ["DO_NOT_TRACK"] = "1"
        import torch
        from transformers import ColModernVBertForRetrieval, ColModernVBertProcessor
        model_id=os.getenv("VHIN_VISUAL_MODEL",MODEL)
        if model_id==MODEL:
            model_class,processor_class=ColModernVBertForRetrieval,ColModernVBertProcessor
        elif model_id==LARGE_MODEL:
            from transformers import ColQwen2ForRetrieval,ColQwen2Processor
            model_class,processor_class=ColQwen2ForRetrieval,ColQwen2Processor
        else:
            raise ValueError("Unsupported native visual checkpoint")

        self.torch = torch
        device = os.getenv("VHIN_VISUAL_DEVICE", "cpu")
        if device not in {"cpu", "cuda"} or (device == "cuda" and not torch.cuda.is_available()):
            raise RuntimeError("Requested visual device is not available")
        self.device = device
        if device == "cpu":
            torch.set_num_threads(max(1, min(8, int(os.getenv("VHIN_VISUAL_THREADS", "4")))))
        revision = os.getenv("VHIN_VISUAL_REVISION", "main")
        dtype = torch.float16 if device == "cuda" else torch.float32
        self.model, info = model_class.from_pretrained(
            model_id, revision=revision, trust_remote_code=False, use_safetensors=True,
            dtype=dtype, attn_implementation="sdpa", output_loading_info=True,
        )
        # Never accept accidentally initialized model weights for a measured run.
        if info.get("missing_keys") or info.get("mismatched_keys"):
            raise RuntimeError("Visual checkpoint is incomplete or incompatible")
        commit = getattr(self.model.config, "_commit_hash", None)
        if not commit or not re.fullmatch(r"[0-9a-f]{40}", commit):
            if not re.fullmatch(r"[0-9a-f]{40}", revision):
                raise RuntimeError("Unable to identify immutable visual model revision")
            commit = revision
        self.processor = processor_class.from_pretrained(
            model_id, revision=commit, trust_remote_code=False)
        self.model.to(device).eval()
        self.identity = f"{model_id}@{commit}/{FORMAT}"
        self.lock = threading.Lock()

    def _encode(self, batch):
        batch = batch.to(self.device)
        with self.lock, self.torch.inference_mode():
            out = self.model(**batch).embeddings[0]
        # Remove actual padding; keep all model-produced attended tokens.
        mask = batch["attention_mask"][0].bool()
        return matrix(out[mask].float().cpu().numpy())

    def image(self, path):
        from PIL import Image
        with Image.open(path) as im:
            batch = self.processor.process_images([im.convert("RGB")], return_tensors="pt")
        return self._encode(batch)

    def query(self, query):
        return self._encode(self.processor.process_queries([query], return_tensors="pt"))


@lru_cache(maxsize=1)
def encoder():
    return NativeEncoder()


def save_visual(store, ident, model, asset_sha, vectors):
    arr=matrix(vectors).astype("<f2")
    with store.connect(True) as db:
        db.execute("INSERT OR REPLACE INTO visual_embeddings VALUES(?,?,?,?,?,?)",
                   (ident,model,asset_sha,*arr.shape,arr.tobytes()))
