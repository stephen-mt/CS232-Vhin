"""Independent native page retrieval over exactly the frozen original PDFs."""
import os
import tempfile
import time
from pathlib import Path
from vhin.documents import DocumentStore,uid
from vhin.visual_retrieval import encoder
from vhin.retrieval import index,search


def evaluate_native(directory,work,docs,questions,dense=True):
    import pymupdf
    from multimedia import sha,ranked_pages,score_pages,summarize
    from vhin.ingest_v2 import page_anchors
    with tempfile.TemporaryDirectory(prefix="vhin-native-") as tmp:
        root=Path(tmp)/"rasters";store=DocumentStore(Path(tmp)/"documents.db")
        started=time.perf_counter()
        for d,ident,_,_ in docs:
            source=directory/"pdfs"/d["filename"]
            if sha(source)!=d["sha256"]:raise ValueError("Original PDF changed")
            raster={}
            with pymupdf.open(source) as pdf:
                if len(pdf)!=d["pages"]:raise ValueError("Page count changed")
                for i,page in enumerate(pdf,1):
                    relative=f"{ident}/pages/page_{i}.png"
                    path=root/relative;path.parent.mkdir(parents=True,exist_ok=True)
                    scale=min(150/72,2200/max(page.rect.width,page.rect.height))
                    pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False);pix.save(path)
                    raster[i]=(relative,pix.width,pix.height)
            store.register(ident,d["filename"],d["sha256"],"application/pdf","raster")
            store.complete(ident,{"pages":len(raster),"evidence":page_anchors(raster),"processing":{"strategy":"raster"}})
        raster_seconds=time.perf_counter()-started
        started=time.perf_counter();native=encoder();load_seconds=time.perf_counter()-started
        cost=index(store,"native",native.identity,native.image,root=root)
        expected=sum(d["pages"] for d,_,_,_ in docs)
        if cost["indexed"]!=expected:raise RuntimeError("Native index coverage incomplete")
        rows=[]
        for q in questions:
            start=time.perf_counter();v=native.query(q["question"])
            result=search(store,q["question"],"native","maxsim",5,query_vector=v,model=native.identity,root=root)
            ranked=ranked_pages(result)
            rows.append(q|{"condition":"pixels","ranked":ranked,"latency_ms":(time.perf_counter()-start)*1000,**score_pages(ranked,q)})
        return {"status":"measured","model":native.identity,"indexed_pages":expected,"expected_pages":expected,
            "raster_seconds":raster_seconds,"model_load_seconds":load_seconds,"indexing":cost,
            "raster_bytes":sum(p.stat().st_size for p in root.rglob("*.png")),
            "summary":{"pixels":summarize(rows)},"records":rows,
            "limitations":["Original page rasters, no OCR or Gemini, exact multi-vector MaxSim. Page retrieval is not answer accuracy."]}
