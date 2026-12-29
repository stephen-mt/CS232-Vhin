"""Independent whole-page pixel retrieval and optional paired hybrid experiment."""
from __future__ import annotations

import time
import os
import tempfile
from pathlib import Path

from vhin.context import ContextStore
from vhin.visual_retrieval import add_page_anchor, encoder, index_pages, pending
from vhin.provider import embed, embedding_model


def render_originals(directory, root, store, docs):
    """Every original page, including pages without extracted text or layout."""
    import pymupdf
    from multimedia import sha
    anchors={}
    for d,ident,_,_ in docs:
        source=directory/"pdfs"/d["filename"]
        if sha(source)!=d["sha256"]:
            raise ValueError("Original PDF changed")
        with pymupdf.open(source) as pdf:
            if len(pdf)!=d["pages"]:
                raise ValueError("Page count changed")
            with store.connect(True) as db:
                db.execute("UPDATE documents SET pages=? WHERE id=?",(len(pdf),ident))
                document=dict(db.execute("SELECT * FROM documents WHERE id=?",(ident,)).fetchone())
            for i,page in enumerate(pdf,1):
                rel=f"{ident}/pages/page_{i}.png"
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True)
                scale=min(150/72,2200/max(page.rect.width,page.rect.height))
                pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
                pix.save(path)
                with store.connect(True) as db:
                    item=add_page_anchor(store,db,document,i,rel,pix.width,pix.height,"document:"+d["filename"])
                anchors[item]={"document":d["filename"],"page":i,"kind":"page_image","bbox":[0,0,1,1]}
    return anchors


def evaluate_native(directory, work, docs, questions, dense=True):
    from multimedia import populate,index,score_pages,summarize,SCOPE
    with tempfile.TemporaryDirectory(prefix="vhin-native-") as tmp:
        root=Path(tmp)/"rasters";store=ContextStore(Path(tmp)/"ontology.db")
        has_text=any(e["element_type"]!="page_image" for _,_,entries,_ in docs for e in entries)
        representation="D" if any(c["vision_enriched"] for _,_,_,c in docs) else "B"
        candidates=populate(store,docs,representation)
        anchors=render_originals(directory,root,store,docs)
        candidates.update(anchors)
        native=encoder()
        started=time.perf_counter()
        while pending(store,native.identity,limit=1):
            n=index_pages(store,root,native,limit=8,cache=Path(os.getenv("VHIN_NATIVE_VECTOR_CACHE",str(work/"native-vector-cache"))))
            if not n:
                raise RuntimeError("Native index made no progress")
            with store.connect() as db:
                done=db.execute("SELECT count(*) FROM visual_embeddings WHERE model=?",(native.identity,)).fetchone()[0]
            print(f"Native page index: {done}/{len(anchors)}",flush=True)
        index_seconds=round(time.perf_counter()-started,2)
        text_model=embedding_model() if has_text and dense else None
        if has_text and dense and not text_model:
            raise RuntimeError("Dense hybrid comparison requires configured text embeddings; use --lexical explicitly")
        if text_model:index(store,text_model,{})
        records=[]
        conditions=["pixels"]+(["text","fusion"] if has_text else [])
        for q in questions:
            start=time.perf_counter()
            v=native.query(q["question"])
            native_ms=(time.perf_counter()-start)*1000
            start=time.perf_counter()
            t=embed(q["question"],query=True) if text_model else None
            text_ms=(time.perf_counter()-start)*1000 if text_model else 0
            for condition in conditions:
                start=time.perf_counter()
                result=store.search(q["question"],SCOPE,"multimodal_hybrid",5,
                    t if condition!="pixels" else None,text_model if condition!="pixels" else None,
                    visual_query=v if condition!="text" else None,
                    visual_model=native.identity if condition!="text" else None,visual_only=condition=="pixels")
                elapsed=(time.perf_counter()-start)*1000
                if condition!="text" and (not result["visual_applied"] or result["visual_coverage"]!=len(anchors)):
                    raise RuntimeError("Native index coverage incomplete; no silent fallback")
                if condition!="pixels" and text_model and result["vector_unavailable"]:
                    raise RuntimeError("Dense text retrieval unexpectedly unavailable")
                ranked=[candidates[r["id"]]|{"id":r["id"]} for r in result["results"]]
                records.append(q|{"condition":condition,"ranked":ranked,
                    "search_ms":round(elapsed,2),"latency_ms":round(elapsed+
                        (native_ms if condition!="text" else 0)+(text_ms if condition!="pixels" else 0),2),
                    **score_pages(ranked,q)})
        summary={k:summarize([r for r in records if r["condition"]==k]) for k in conditions}
        for k,s in summary.items():print("Native",k,s["page_recall_at_5"],flush=True)
        return {"status":"measured","model":native.identity,"indexed_pages":len(anchors),
                "expected_pages":sum(d["pages"] for d,_,_,_ in docs),"index_seconds":index_seconds,
                "text_representation":representation if has_text else None,"text_embedding_model":text_model,
                "summary":summary,"records":records,
                "limitations":["Pixels uses original page images without OCR or Gemini. Text and fusion use the same cached extracted elements when present.",
                "Pixels ranks distinct whole pages; text and fusion return physical elements or whole-page evidence. Each condition returns at most five results and has the same source corpus.",
                "Native latency includes query encoding and search (model loading and page indexing are excluded). A page hit does not establish answer accuracy or crop localization.",
                "No reference labels or questions are used to build the page vectors. Model training contamination with this benchmark has not been independently audited."]}
