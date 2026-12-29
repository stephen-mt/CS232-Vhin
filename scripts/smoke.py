"""Exercise actual services; optional configured chat and real document upload."""
import argparse
import json
import time
from pathlib import Path
import httpx

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default="http://127.0.0.1:8000")
    p.add_argument("--document",type=Path)
    p.add_argument("--processing",choices=["pdf_text","layout","ocr","vision","raster"],default="layout")
    p.add_argument("--query",default="return policy")
    p.add_argument("--chat",action="store_true")
    p.add_argument("--index",action="store_true",help="Build and test real configured dense text embeddings")
    args=p.parse_args()
    with httpx.Client(base_url=args.url,timeout=200,trust_env=False) as c:
        def req(method,path,**kwargs):
            r=c.request(method,"/api"+path,**kwargs);r.raise_for_status();return r.json()
        health=req("GET","/health");assert health["ready"]
        print("PASS document API")
        scope={}
        if args.document:
            with args.document.open("rb") as f:
                created=req("POST","/documents",files={"file":(args.document.name,f)},data={"strategy":args.processing})
            ident=created["id"]
            deadline=time.monotonic()+900
            while time.monotonic()<deadline:
                doc=next(d for d in req("GET","/documents") if d["id"]==ident)
                if doc["status"] in ("ready","failed"):break
                time.sleep(2)
            assert doc["status"]=="ready",doc
            evidence=req("GET",f"/documents/{ident}/evidence")
            pages=[e for e in evidence if e["element_type"]=="page_image"]
            assert len(pages)==doc["pages"]
            for e in pages:
                r=c.get(f"/api/evidence/{e['id']}/image/page");r.raise_for_status();assert r.content.startswith(b"\x89PNG")
            print("PASS upload, processing, source page images",doc["processing"])
            asset=req("GET",f"/ontology/assets/document:{ident}")
            assert asset["sha256"]==doc["sha256"] and asset["pages"]==doc["pages"]
            print("PASS document ontology provenance")
            scope={"document_ids":[ident]}
            if args.processing!="raster":
                for strategy in ("text","structure"):
                    result=req("POST","/search",json={"query":args.query,"strategy":strategy,**scope})
                    assert result["ranker"]=="bm25" and result["results"],result
                    assert all(r["document_id"]==ident for r in result["results"])
                print("PASS text and structure search")
        if args.index:
            cost=req("POST","/index",json={"strategy":"structure","ranker":"dense",**scope})
            assert cost["indexed"]>0,cost
            result=req("POST","/search",json={"query":args.query,"strategy":"structure","ranker":"rrf",**scope})
            assert result["vector_coverage"]==result["candidate_count"] and result["results"]
            print("PASS configured dense index and RRF")
        s=req("POST","/sessions",json={"strategy":"structure",**scope})["id"]
        if health["services"]["warehouse"]:
            tables=req("GET","/manifest")["tables"]
            if tables:
                table=next(iter(tables))
                r=req("POST",f"/sessions/{s}/sql",json={"sql":f'SELECT COUNT(*) AS total FROM "{table}"'})
                assert r["rows"][0][0]==tables[table]["row_count"]
                req("POST",f"/sessions/{s}/chart",json={"result_id":r["id"],"kind":"kpi","y":"total"})
                other=req("POST","/sessions",json={})["id"]
                assert c.get(f"/api/sessions/{other}/results/{r['id']}").status_code==404
                assert c.post(f"/api/sessions/{s}/sql",json={"sql":"DROP TABLE sales"}).is_error
                print("PASS DuckDB execution, chart, isolation, SQL guard")
                asset=req("GET",f"/ontology/assets/dataset:{table}")
                assert asset["snapshot_id"]==r["snapshot_id"] and asset["row_count"]==tables[table]["row_count"]
                metrics=req("GET","/metrics")
                if metrics:
                    m=metrics[0];asset=req("GET",f"/ontology/assets/metric:{m['id']}")
                    result=req("POST",f"/sessions/{s}/metric",json={"metric_id":m["id"]})
                    assert result["metric"]["definition"]==asset["definition"] and result["snapshot_id"]==asset["snapshot_id"]
                print("PASS semantic catalog and snapshot-bound metric execution")
        if args.chat:
            if not health["providers"]["chat"]:raise RuntimeError("Gemini chat not configured")
            final=None
            with c.stream("POST",f"/api/sessions/{s}/messages",json={"question":args.query}) as response:
                response.raise_for_status();event=""
                for line in response.iter_lines():
                    if line.startswith("event: "):event=line[7:]
                    if line.startswith("data: ") and event=="final":final=json.loads(line[6:])
                    if line.startswith("data: ") and event=="error":raise RuntimeError(line)
            assert final and final["answer"] and (final["evidence_ids"] or final["result_id"] or final.get("ontology_ids"))
            print("PASS live agent with provenance (not answer accuracy)")
if __name__=="__main__":main()
