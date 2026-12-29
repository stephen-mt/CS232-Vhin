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


def add_page_anchor(store, db, document, page, path, width, height, source_key):
    """A full original page is evidence, not an invented crop or a fact."""
    from .context import KnowledgeDraft, dump
    prior = db.execute("SELECT item_id FROM visual_pages WHERE document_id=? AND page_num=?",
                       (document["id"], page)).fetchone()
    if prior:
        return prior[0]
    # Stable identifiers bind this source version and page, not query content.
    eid = "native-page-" + hashlib.sha256(f"{document['id']}:{page}".encode()).hexdigest()[:32]
    db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (eid, document["id"], page, PAGE_KIND, dump([0,0,1,1]), width, height,
                path, None, "", None, None, None, 0))
    item = store._learned(db, KnowledgeDraft(domain_id=document["domain_id"],
        title=f"{document['filename'][:160]} · p.{page} · original page",
        concept_key=eid, body="Original page image. Inspect the pixels before drawing factual conclusions.",
        kind="snippet", source_kind="extracted", source_ref=document["filename"],
        source_version=document["sha256"], evidence_ids=[eid]),
        source_key, document["sha256"],ident=eid)
    db.execute("INSERT INTO visual_pages VALUES(?,?,?,?,?)",
               (item, document["id"], page, path, eid))
    return item


def backfill_pages(store, root):
    """Index ready current versions only, and preserve snippet retirement."""
    from PIL import Image
    with store.connect() as db:
        docs = [dict(r) for r in db.execute("""
          SELECT d.*, s.source_key FROM documents d JOIN evidence e ON d.id=e.document_id
          JOIN item_evidence ie ON e.id=ie.evidence_id JOIN snippet_sources s ON s.item_id=ie.item_id
          WHERE d.status='ready' AND s.active=1 AND d.mime IN ('application/pdf','image/png','image/jpeg')
          AND e.element_type<>'page_image' GROUP BY d.id,s.source_key
        """)]
        present = {(r[0],r[1]) for r in db.execute("SELECT document_id,page_num FROM visual_pages")}
    count = 0
    for d in docs:
        for page in range(1, d["pages"]+1):
            if (d["id"],page) in present:
                continue
            rel = f"{d['id']}/pages/page_{page}.png"
            try:
                p = asset_path(root, rel)
                with Image.open(p) as im:
                    w,h=im.size
            except (ValueError,OSError):
                continue
            with store.connect(True) as db:
                # A replacement may have been published during disk access.
                if not db.execute("""SELECT 1 FROM evidence e JOIN item_evidence ie ON e.id=ie.evidence_id
                    JOIN snippet_sources s ON s.item_id=ie.item_id
                    WHERE e.document_id=? AND s.active=1 AND s.source_key=? AND e.element_type<>'page_image' LIMIT 1""",
                    (d["id"],d["source_key"])).fetchone():
                    continue
                add_page_anchor(store,db,d,page,rel,w,h,d["source_key"])
                count+=1
    return count


def pending(store, model=None, limit=8):
    with store.connect() as db:
        return [dict(r) for r in db.execute("""
           SELECT p.* FROM visual_pages p JOIN snippet_sources s ON s.item_id=p.item_id
           JOIN documents d ON d.id=p.document_id
           WHERE s.active=1 AND d.status='ready'
           AND (? IS NULL OR NOT EXISTS(SELECT 1 FROM visual_embeddings v WHERE v.item_id=p.item_id AND v.model=?))
           ORDER BY p.document_id,p.page_num LIMIT ?
        """,(model,model,limit))]


def save(store, item, model, asset_sha, vectors):
    arr=matrix(vectors).astype("<f2")
    with store.connect(True) as db:
        if not db.execute("SELECT 1 FROM visual_pages p JOIN snippet_sources s ON s.item_id=p.item_id WHERE p.item_id=? AND s.active=1",(item,)).fetchone():
            return False
        db.execute("INSERT OR REPLACE INTO visual_embeddings VALUES(?,?,?,?,?,?)",
                   (item,model,asset_sha,*arr.shape,arr.tobytes()))
    return True


def index_pages(store, root, model, limit=8, cache=None):
    """Resume from durable page vectors; cached arrays are local, never labels."""
    count=0
    for p in pending(store,model.identity,limit):
        path=asset_path(root,p["asset_path"])
        checksum=digest(path)
        target=None
        if cache is not None:
            target=Path(cache)/hashlib.sha256(f"{model.identity}:{checksum}".encode()).hexdigest()
            target=target.with_suffix(".npy")
            target.parent.mkdir(parents=True,exist_ok=True)
        if target is not None and target.exists():
            vec=np.load(target,allow_pickle=False)
        else:
            vec=model.image(path)
            if target is not None:
                tmp=target.with_suffix(".tmp.npy")
                np.save(tmp,matrix(vec).astype("<f2"),allow_pickle=False)
                tmp.replace(target)
        if digest(path)!=checksum:
            raise RuntimeError("Visual asset changed during indexing")
        count+=int(save(store,p["item_id"],model.identity,checksum,vec))
    return count


def rank_pages(db, eligible, query, model, limit):
    if query is None or not model:
        return [],{},0
    q=matrix(query)
    scored=[]; pages={}
    # Scope the database query before scoring or normalization.
    import json
    rows=db.execute("""SELECT v.*,p.document_id,p.page_num FROM visual_embeddings v
      JOIN visual_pages p ON p.item_id=v.item_id JOIN documents d ON d.id=p.document_id
      JOIN snippet_sources s ON s.item_id=p.item_id
      WHERE v.model=? AND d.status='ready' AND s.active=1
      AND v.item_id IN (SELECT value FROM json_each(?))""",(model,json.dumps(list(eligible))))
    for row in rows:
        if row["dim"]!=q.shape[1] or not 1<=row["tokens"]<=8192 or len(row["vectors"])!=2*row["tokens"]*row["dim"]:
            continue
        try:
            vec=np.frombuffer(row["vectors"],dtype="<f2").reshape(row["tokens"],row["dim"])
            score=maxsim(q,vec)
        except ValueError:
            continue
        ident=row["item_id"]
        pages[ident]=(row["document_id"],row["page_num"])
        scored.append((ident,score))
    scored.sort(key=lambda x:(-x[1],x[0]))
    return scored[:limit],pages,len(scored)


def fuse_page_streams(text_leaders, item_pages, visual_hits, native_pages):
    """One RRF vote per modality at page level, avoiding triple-counted text.

    Text leaders already integrate BM25, dense evidence and document priors.
    This stage treats native image retrieval as an independent equal stream.
    """
    leaders={item_pages[i]:i for i,_ in text_leaders}
    scores={}; details={}
    for rank,(ident,_) in enumerate(text_leaders,1):
        scores[ident]=1/(60+rank)
        details[ident]={"visual_fusion_text_rank":rank}
    for rank,(ident,score) in enumerate(visual_hits,1):
        page=native_pages[ident]
        leader=leaders.get(page,ident)
        item_pages[leader]=page
        scores[leader]=scores.get(leader,0)+1/(60+rank)
        details.setdefault(leader,{}).update(visual_page_id=ident,visual_page_score=score,
            visual_fusion_image_rank=rank)
    return scores,details
