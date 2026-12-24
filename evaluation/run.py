"""Reproducible retrieval ablation, isolated from production data."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
from vhin.context import ContextStore, KnowledgeDraft, Scope, dump
from vhin.provider import embed, embedding_model
MODES = ("keyword_strict", "hybrid_text", "multimodal_hybrid", "hybrid_authority", "multimodal_ontorank")
SCOPE = Scope(domains=["retail"], datasets=["sales"])


def load_corpus(store, corpus):
    store.domain("retail", "Retail")
    store.domain("private", "Out of scope")
    with store.connect(True) as db:
        db.execute("INSERT INTO documents(id,filename,sha256,mime,domain_id,status,created_at,updated_at) VALUES('fixture','synthetic.pdf','fixture','application/pdf','retail','ready','2026-01-01','2026-01-01')")
        for n, item in enumerate(corpus["items"], 1):
            media = item.get("media", {})
            ids = []
            if media:
                eid = "ev-" + item["id"]
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (eid,"fixture",n,"table" if "table" in media else "picture",dump([0.1,0.1,0.9,0.9]),612,792,"fixture",None,item["body"],None,media.get("table"),media.get("summary"),int("summary" in media)))
                ids = [eid]
            store._create(db, KnowledgeDraft(domain_id="retail", title=item["title"], concept_key=item["id"], body=item["body"], synonyms=item.get("aliases",[]), assets=["sales"], evidence_ids=ids, source_kind="extracted" if media else "modeled"), item["id"])
            db.execute("UPDATE items SET status='certified' WHERE id=?", (item["id"],))
            # Hard negative: exact matching out-of-scope copy must never leak.
            store._create(db, KnowledgeDraft(domain_id="private",title=item["title"],body=item["body"],concept_key=item["id"]), "private-"+item["id"])
            db.execute("UPDATE items SET status='certified' WHERE id=?", ("private-"+item["id"],))
        store._create(db, KnowledgeDraft(domain_id="retail",title="Recognized net revenue legacy",body="Include all refunds and cancellations",concept_key="revenue",assets=["sales"]), "legacy")
        db.execute("UPDATE items SET status='deprecated' WHERE id='legacy'")
    for source,target,kind in corpus["edges"]:
        store.edge(source,target,kind,True)


def score(ranked, relevant, k=5):
    hits = [int(i in relevant) for i in ranked[:k]]
    dcg = sum(hit/math.log2(i+2) for i,hit in enumerate(hits))
    ideal = sum(1/math.log2(i+2) for i in range(min(k,len(relevant))))
    return {"recall_at_5":sum(hits)/len(relevant),"mrr_at_5":next((1/(i+1) for i,hit in enumerate(hits) if hit),0),"ndcg_at_5":dcg/ideal,"hit_at_1":hits[0] if hits else 0}


def run(corpus, dense=False):
    with tempfile.TemporaryDirectory(prefix="vhin-eval-") as tmp:
        store = ContextStore(Path(tmp)/"ontology.db")
        load_corpus(store, corpus)
        model = embedding_model() if dense else None
        if dense and not model:
            raise RuntimeError("Dense requested but no embedding provider configured")
        index_started=time.perf_counter()
        if model:
            for variant in ("text","media"):
                # No fake vectors or silent fallback in the dense benchmark.
                for ident,text,digest in store.embedding_texts(variant,model,1000):
                    assert store.save_embedding(ident,variant,model,digest,embed(text))
        index_ms=(time.perf_counter()-index_started)*1000
        records=[]
        for item in corpus["items"]:
            for n,query in enumerate(item["queries"],1):
                start=time.perf_counter()
                vector=embed(query,query=True) if model else None
                embedding_ms=(time.perf_counter()-start)*1000 if model else 0
                for mode in MODES:
                    start=time.perf_counter()
                    result=store.search(query,SCOPE,mode,5,vector,model)
                    elapsed=(time.perf_counter()-start)*1000
                    ids=[i["id"] for i in result["results"]]
                    if model and mode!="keyword_strict" and result["vector_unavailable"]:
                        raise RuntimeError("Dense benchmark unexpectedly fell back")
                    records.append({"question_id":f'{item["id"]}-{n}',"query":query,"category":item.get("category","policy"),"expected":[item["id"]],"mode":mode,"effective_mode":result["effective_mode"],"ranked_ids":ids,"vector_coverage":result["vector_coverage"],"scope_violations":sum(i.startswith("private-") or i=="legacy" for i in ids),"latency_ms":elapsed+(embedding_ms if mode!="keyword_strict" else 0),**score(ids,{item["id"]})})
        summary={}
        for mode in MODES:
            rows=[r for r in records if r["mode"]==mode]
            summary[mode]={k:round(statistics.mean(r[k] for r in rows),4) for k in ("recall_at_5","mrr_at_5","ndcg_at_5","hit_at_1")}
            durations=sorted(r["latency_ms"] for r in rows)
            summary[mode].update(p50_ms=round(statistics.median(durations),2),p95_ms=round(durations[math.ceil(.95*len(durations))-1],2),scope_violations=sum(r["scope_violations"] for r in rows),effective_modes=sorted({r["effective_mode"] for r in rows}),by_category={cat:round(statistics.mean(r["recall_at_5"] for r in rows if r["category"]==cat),4) for cat in sorted({r["category"] for r in rows})})
        return {"run_date":datetime.now(timezone.utc).date().isoformat(),"corpus_sha256":hashlib.sha256((ROOT/"corpus.json").read_bytes()).hexdigest(),"question_count":len(records)//len(MODES),"eligible_items":len(corpus["items"]),"embedding_model":model,"index_ms":round(index_ms,2),"summary":summary,"records":records}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dense",action="store_true",help="Require real configured embeddings")
    parser.add_argument("--output",type=Path,default=Path("data/evaluation.json"))
    args=parser.parse_args()
    report=run(json.loads((ROOT/"corpus.json").read_text()), args.dense)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="records"},indent=2))
    if any(mode["scope_violations"] for mode in report["summary"].values()):
        raise SystemExit("Scope isolation failed")


if __name__=="__main__":
    main()
