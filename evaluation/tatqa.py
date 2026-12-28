"""Frozen external TAT-QA test-gold subset. Corpus construction never reads labels."""
import argparse
import collections
import hashlib
import json
import math
import re
from pathlib import Path
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
from vhin.context import ContextStore, KnowledgeDraft, Scope, dump, now
from vhin.provider import embed, embedding_model
from run import MODES, score

MANIFEST = json.loads((ROOT / "tatqa_manifest.json").read_text())
SCOPE = Scope(domains=["tatqa"], datasets=[])


def load_input(path, subset=False):
    raw = path.read_bytes()
    if subset:
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    else:
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != MANIFEST["source_git_blob"]:
            raise ValueError("TAT-QA source differs from the frozen Git blob")
        records = json.loads(raw)
    by_id = {x["table"]["uid"]: x for x in records}
    selected = [by_id[i] for i in MANIFEST["table_uids"]]
    if sum(len(x["questions"]) for x in selected) != MANIFEST["question_count"]:
        raise ValueError("Frozen question count differs")
    return selected


def table_id(context):
    return "table-" + context["table"]["uid"]


def paragraph_id(p):
    return "para-" + p["uid"]


def markdown(rows):
    def row(cells):
        return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
    width = max(map(len, rows))
    padded = [list(r) + [""] * (width - len(r)) for r in rows]
    return "\n".join([row(padded[0]), row(["---"] * width), *(row(r) for r in padded[1:])])


def populate(store, records):
    if store.domains():
        raise ValueError("Benchmark requires a fresh isolated ontology database")
    store.domain("tatqa", "TAT-QA financial reports", "Independent external parsed table and paragraph collection")
    with store.connect(True) as db:
        for ctx in records:
            # No questions, labels, facts, mappings, or derivations in the corpus.
            tid = table_id(ctx)
            document = "doc-" + ctx["table"]["uid"]
            source = "TAT-QA context " + ctx["table"]["uid"]
            version = hashlib.sha256(dump({"table":ctx["table"],"paragraphs":ctx["paragraphs"]}).encode()).hexdigest()
            rows = ctx["table"]["table"]
            flat = " ".join(str(cell) for row in rows for cell in row if str(cell).strip())
            # The upstream dataset provides parsed data, not page rasters.
            # Represent structured table text, never invent a visual or bounding box.
            db.execute("INSERT INTO documents(id,filename,sha256,mime,domain_id,status,created_at,updated_at) VALUES(?,?,?,?,?,'ready',?,?)",
                       (document,source,version,"application/json","tatqa",now(),now()))
            eid = "ev-" + tid
            db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (eid,document,1,"table","[]",0,0,"",None,flat,None,markdown(rows),None,0))
            items = [(tid,"Financial report table",flat,[eid])]
            items.extend((paragraph_id(p),"Financial report paragraph",p["text"],[]) for p in ctx["paragraphs"])
            for ident,title,body,evidence in items:
                if not body.strip():
                    continue
                if db.execute("SELECT 1 FROM items WHERE id=?",(ident,)).fetchone():
                    raise ValueError("Duplicate corpus item ID")
                store._create(db,KnowledgeDraft(domain_id="tatqa",title=title,body=body,concept_key=ident,
                    kind="snippet",source_kind="extracted",source_ref=source,source_version=version,
                    evidence_ids=evidence),ident)
                db.execute("INSERT INTO snippet_sources VALUES(?,?,?,?,?,?)",(ident,document,version,1,"",now()))


def questions(records):
    for ctx in records:
        paragraphs = {str(p["order"]): paragraph_id(p) for p in ctx["paragraphs"]}
        for q in ctx["questions"]:
            # The gold mapping is used only to score. It locates relevant cells
            # and paragraphs, and is more precise than the coarse answer_from.
            relevant=set()
            for mapping in q["mappings"]:
                for key in mapping:
                    if key=="table": relevant.add(table_id(ctx))
                    elif key.startswith("paragraph_"): relevant.add(paragraphs[key.split("_",1)[1]])
            if not relevant:
                raise ValueError("No mapped gold evidence for "+q["uid"])
            yield q,relevant


def metrics(ranked, relevant):
    return score(ranked,relevant) | {"all_evidence_at_5":int(relevant.issubset(ranked[:5])),
                                     "zero_hit_at_5":int(not relevant.intersection(ranked[:5]))}


def aggregate(rows):
    fields=("recall_at_5","mrr_at_5","ndcg_at_5","hit_at_1","all_evidence_at_5","zero_hit_at_5")
    out={k:round(statistics.mean(r[k] for r in rows),4) for k in fields}
    times=sorted(r["latency_ms"] for r in rows)
    return out | {"count":len(rows),"p50_ms":round(statistics.median(times),2),
                  "p95_ms":round(times[math.ceil(.95*len(times))-1],2),
                  "effective_modes":sorted(set(r["effective_mode"] for r in rows))}


def build_index(store):
    model=embedding_model()
    if not model:raise RuntimeError("Dense provider not configured")
    for variant in ("text","media"):
        for ident,body,digest in store.embedding_texts(variant,model,10000):
            if not store.save_embedding(ident,variant,model,digest,embed(body)):
                raise RuntimeError("Index write failed")
    return model


def conservative_answer_match(answer, gold, scale):
    """Transparent strict diagnostic, not the official TAT-QA EM/F1 scorer.
    Numeric answers with competing values and paraphrases remain unmatched.
    """
    if not answer:return False
    def norm(x):
        return " ".join(re.findall(r"[\w]+",str(x).casefold()))
    if isinstance(gold,(int,float)):
        values=re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?",answer)
        if len(values)!=1:return False
        expected=scale.casefold()
        if expected=="percent" and not re.search(r"%|\bpercent\b",answer,re.I):return False
        if expected in {"thousand","million","billion"} and not re.search(r"\b"+expected+r"s?\b",answer,re.I):return False
        if not expected and re.search(r"%|\b(?:percent|thousand|million|billion)s?\b",answer,re.I):return False
        try:return math.isclose(float(values[0].replace(",","")),float(gold),rel_tol=1e-6,abs_tol=1e-6)
        except ValueError:return False
    if isinstance(gold,list):
        if len(gold)==1:return norm(answer)==norm(gold[0])
        return sorted(norm(x) for x in re.split(r"[;\n]+",answer) if x.strip())==sorted(norm(x) for x in gold)
    return norm(answer)==norm(gold)


def retrieval(records,dense=False):
    with tempfile.TemporaryDirectory(prefix="vhin-tatqa-") as tmp:
        store=ContextStore(Path(tmp)/"ontology.db")
        populate(store,records)
        model=build_index(store) if dense else None
        rows=[]
        for i,(q,relevant) in enumerate(questions(records),1):
            start=time.perf_counter()
            vector=embed(q["question"],query=True) if model else None
            query_ms=(time.perf_counter()-start)*1000
            for mode in MODES:
                start=time.perf_counter()
                result=store.search(q["question"],SCOPE,mode,5,vector,model)
                ids=[x["id"] for x in result["results"]]
                if dense and mode!="keyword_strict" and result.get("vector_unavailable"):
                    raise RuntimeError("Dense mode unexpectedly fell back")
                rows.append({"question_id":q["uid"],"question":q["question"],"answer_from":q["answer_from"],
                             "answer_type":q["answer_type"],"mode":mode,"effective_mode":result["effective_mode"],
                             "expected":sorted(relevant),"ranked_ids":ids,"missing":sorted(relevant-set(ids)),
                             "latency_ms":(time.perf_counter()-start)*1000+(query_ms if mode!="keyword_strict" else 0),
                             **metrics(ids,relevant)})
            if i%50==0:print(f"Evaluated {i}/{MANIFEST['question_count']} questions",flush=True)
        summary={}
        for mode in MODES:
            group=[r for r in rows if r["mode"]==mode]
            summary[mode]=aggregate(group)|{"by_source":{source:aggregate([r for r in group if r["answer_from"]==source]) for source in sorted({r["answer_from"] for r in group})}}
        return {"manifest":MANIFEST,"embedding_model":model,"items":len(store.list_items()),"summary":summary,"records":rows}


def agent(records,url,limit):
    """Real API tool loop; separate session per question; all errors retained.
    Answer scores are deliberately deferred to independent human/official grading.
    """
    import httpx
    profile="tatqa-frozen-"+str(int(time.time()))
    with httpx.Client(base_url=url,timeout=200,trust_env=False) as client:
        health=client.get("/api/health");health.raise_for_status();config=health.json()
        r=client.get("/api/domains");r.raise_for_status()
        if {d["id"] for d in r.json()}!={"tatqa"}:raise ValueError("Refusing agent evaluation outside isolated TAT-QA ontology")
        r=client.post("/api/profiles",json={"id":profile,"name":"TAT-QA evaluation",
            "instructions":"Answer using the available financial report sources. If the evidence is insufficient, say so.",
            "domains":["tatqa"],"datasets":[],"tools":["ontology_search","ontology_get_asset_info","ontology_list_domains"],
            "mode":"multimodal_ontorank"});r.raise_for_status()
        chosen=sorted(questions(records),key=lambda x:x[0]["uid"])[:limit]
        results=[]
        for q,relevant in chosen:
            row={"question_id":q["uid"],"question":q["question"],"expected":sorted(relevant),
                 "answer_from":q["answer_from"],"answer_type":q["answer_type"],"gold_answer":q["answer"],"scale":q["scale"]}
            start=time.perf_counter()
            try:
                r=client.post("/api/sessions",json={"profile_id":profile});r.raise_for_status()
                sid=r.json()["id"];row["session_id"]=sid
                event=None
                with client.stream("POST",f"/api/sessions/{sid}/messages",json={"question":q["question"]}) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if line.startswith("event: "):event=line[7:]
                        elif line.startswith("data: ") and event in {"final","error"}:
                            final=json.loads(line[6:])
                            if event=="final":
                                ids=set(final.get("cited_knowledge_ids",[]))
                                row.update(status="answered",answer=final.get("answer"),cited_ids=sorted(ids),
                                           citation_recall=len(ids&relevant)/len(relevant),
                                           all_evidence_cited=relevant.issubset(ids),
                                           grounding_status=final.get("grounding_status"),retrieved_ids=final.get("retrieved_ids",[]),
                                           strict_answer_match=conservative_answer_match(final.get("answer"),q["answer"],q["scale"]),trace=final.get("trace",[]))
                            else:row.update(status="error",error=final.get("error","Agent error"))
                if "status" not in row:row.update(status="error",error="Stream ended without final event")
            except Exception as exc:row.update(status="error",error=type(exc).__name__)
            row["latency_ms"]=(time.perf_counter()-start)*1000;results.append(row)
            print(f"{len(results)}/{len(chosen)} {row['status']}",flush=True)
        return {"manifest":MANIFEST,"profile":profile,"attempted":len(results),
                "status_counts":dict(collections.Counter(r["status"] for r in results)),
                "mean_citation_recall":statistics.mean(r.get("citation_recall",0) for r in results),
                "all_evidence_cited_rate":statistics.mean(bool(r.get("all_evidence_cited")) for r in results),
                "strict_answer_match_rate":statistics.mean(bool(r.get("strict_answer_match")) for r in results),
                "answer_metric":"Conservative exact/one-number check; NOT official EM/F1 or semantic accuracy. Errors count as non-matches. Raw answers retained.",
                "health":config,"records":results}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--subset",action="store_true",help="Trusted preselected JSONL; full source blob verification unavailable")
    p.add_argument("--dense",action="store_true")
    p.add_argument("--prepare",type=Path,help="Create isolated benchmark ontology database, not a live database")
    p.add_argument("--agent-url",help="Run real agent on the isolated deployment")
    p.add_argument("--agent-limit",type=int,default=20)
    p.add_argument("--output",type=Path,default=Path("data/tatqa.json"))
    args=p.parse_args()
    records=load_input(args.input,args.subset)
    if args.prepare:
        store=ContextStore(args.prepare)
        populate(store,records)
        if args.dense:build_index(store)
        print("Prepared isolated TAT-QA ontology");return
    if args.agent_url:
        if not 1<=args.agent_limit<=MANIFEST["question_count"]:p.error("Invalid agent limit")
        report=agent(records,args.agent_url,args.agent_limit)
    else:report=retrieval(records,args.dense)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in {"records","manifest"}},indent=2))


if __name__=="__main__":main()
