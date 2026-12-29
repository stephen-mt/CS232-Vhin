"""Document-first local API. SQL remains isolated in the read-only warehouse."""
from __future__ import annotations
import asyncio
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import threading
import time
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from .documents import DocumentStore, uid
from . import retrieval
from .workspace import Workspace
from .metrics import definitions, compile_metric, MetricQuery
from .charts import ChartRequest, chart
from .agent import run_agent, VisualToolResult
from .provider import model_config, embedding_model, embed
from .visual_retrieval import enabled, encoder, asset_path

WH=os.getenv("VHIN_WAREHOUSE_URL","http://duckdb-worker:8012")
store=DocumentStore(os.getenv("VHIN_DOCUMENT_DB","/tmp/vhin-v3/documents.db"))
state=Workspace(os.getenv("VHIN_SESSIONS_DB","/tmp/vhin-v3/sessions.db"))
uploads=Path(os.getenv("VHIN_UPLOADS","/tmp/vhin-v3/uploads"))
evidence_root=Path(os.getenv("VHIN_EVIDENCE","/tmp/vhin-v3/evidence"))
uploads.mkdir(parents=True,exist_ok=True)
app=FastAPI(title="Vhin document retrieval")
index_lock=threading.Lock()
index_status={"state":"idle"}

@app.exception_handler(ValueError)
async def invalid(req,exc):return JSONResponse({"detail":str(exc)},status_code=400)
@app.exception_handler(KeyError)
async def missing(req,exc):return JSONResponse({"detail":"Object not found"},status_code=404)


async def warehouse(method,path,data=None,timeout=25):
    try:
        async with httpx.AsyncClient(timeout=timeout,trust_env=False) as c:
            response=await c.request(method,WH+path,json=data)
        if response.is_error:
            raise HTTPException(response.status_code,response.json().get("detail","Warehouse request failed"))
        return response.json()
    except httpx.HTTPError as e:raise HTTPException(503,"Data warehouse unavailable") from e


class Selection(BaseModel):
    strategy:Literal["text","structure","vision","native"]="structure"
    ranker:Literal["bm25","dense","rrf","maxsim"]="bm25"
    page_aware:bool=False
    document_ids:list[str]|None=Field(default=None,max_length=500)
    @model_validator(mode="after")
    def compatible(self):
        if (self.strategy=="native")!=(self.ranker=="maxsim"):
            raise ValueError("Native visual retrieval uses MaxSim; text representations use BM25, dense or RRF")
        if self.strategy=="native" and self.page_aware:
            raise ValueError("Native retrieval already ranks pages")
        return self


class Search(Selection):
    query:str=Field(min_length=1,max_length=2000)
    top_k:int=Field(default=5,ge=1,le=50)


def configured_encoder(strategy):
    if strategy=="native":
        if not enabled():
            raise ValueError("Native visual model is disabled; enable compose.visual.yaml")
        model=encoder()
        return model.identity,model.image,model.query
    model=embedding_model()
    if not model:
        raise ValueError("Configure an embedding model or choose BM25")
    return model,embed,lambda text:embed(text,query=True)


def perform_search(q:Search):
    start=time.perf_counter()
    model=vector=None
    if q.ranker!="bm25":
        try:
            model,_,encode=configured_encoder(q.strategy)
            vector=encode(q.query)
        except ValueError:raise
        except Exception as exc:raise ValueError(f"Requested model unavailable ({type(exc).__name__}); no fallback") from exc
    result=retrieval.search(store,q.query,q.strategy,q.ranker,q.top_k,page_aware=q.page_aware,
        document_ids=q.document_ids,query_vector=vector,model=model)
    result["total_query_ms"]=round((time.perf_counter()-start)*1000,3)
    # Missing enrichment is visible rather than misreported as successful vision.
    if q.strategy=="vision":
        docs=[d for d in store.list_documents() if d["status"]=="ready" and (q.document_ids is None or d["id"] in q.document_ids)]
        missing=[d["filename"] for d in docs if d["strategy"]!="vision" or (d["processing"] or {}).get("vision_missing",0)]
        if missing:result["warning"]="Vision descriptions are missing or incomplete in: "+", ".join(missing)
    return result


@app.get("/api/health")
async def health():
    try: wh=(await warehouse("GET","/health",timeout=3))["ready"]
    except Exception:wh=False
    return {"ready":True,"services":{"documents":True,"warehouse":wh},"providers":model_config(),
            "native_visual":{"enabled":enabled()},"index":dict(index_status)}


@app.get("/api/documents")
def documents():return store.list_documents()


@app.post("/api/documents")
async def upload(file:UploadFile=File(...),strategy:str=Form("layout")):
    name=Path(file.filename or "").name
    mime={".pdf":"application/pdf",".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg"}.get(Path(name).suffix.lower())
    if not mime:raise ValueError("Upload a PDF, PNG or JPEG")
    if strategy=="vision" and not model_config()["vision"]:raise ValueError("Configure Gemini vision before choosing visual enrichment")
    data=await file.read(20*1024*1024+1)
    if not data or len(data)>20*1024*1024:raise ValueError("File limit: 20 MiB")
    if not ((mime=="application/pdf" and data[:5]==b"%PDF-") or (mime=="image/png" and data[:8]==b"\x89PNG\r\n\x1a\n") or (mime=="image/jpeg" and data[:2]==b"\xff\xd8")):raise ValueError("File signature does not match its extension")
    ident=uid();path=uploads/ident;path.write_bytes(data)
    try:
        out=store.register(ident,name[:200],hashlib.sha256(data).hexdigest(),mime,strategy)
        if out["duplicate"]:path.unlink()
        return out
    except Exception:path.unlink(missing_ok=True);raise


@app.post("/api/documents/{ident}/retry")
def retry(ident:str):
    store.retry(ident);return {"queued":True}
@app.get("/api/documents/{ident}/evidence")
def doc_evidence(ident:str):return store.document_evidence(ident)
@app.get("/api/documents/{ident}/source")
def original(ident:str):
    d=store.document(ident)
    return FileResponse(asset_path(uploads,ident),media_type=d["mime"],filename=d["filename"])
@app.get("/api/evidence/{ident}")
def get_evidence(ident:str):return store.evidence(ident)
@app.get("/api/evidence/{ident}/image/{kind}")
def evidence_image(ident:str,kind:Literal["page","crop"]):
    e=store.evidence(ident);rel=e.get(kind+"_image_path")
    if not rel:raise KeyError(ident)
    return FileResponse(asset_path(evidence_root,rel),media_type="image/png")
@app.post("/api/search")
def search(q:Search):return perform_search(q)
@app.get("/api/index")
def index_info():return dict(index_status)|store.storage()
@app.post("/api/index")
def build_index(q:Selection):
    if q.ranker=="bm25":raise ValueError("BM25 index is created during ingestion")
    if not index_lock.acquire(False):raise HTTPException(409,"An index is already being built")
    index_status.update(state="indexing",strategy=q.strategy,error=None)
    try:
        model,encode,_=configured_encoder(q.strategy)
        result=retrieval.index(store,q.strategy,model,encode,root=evidence_root,document_ids=q.document_ids,cache={})
        index_status.update(state="ready",**result)
        return result
    except Exception as exc:
        index_status.update(state="failed",error=type(exc).__name__)
        raise HTTPException(422,str(exc) if isinstance(exc,ValueError) else f"Index failed ({type(exc).__name__}); check model, checkpoint and quota") from exc
    finally:index_lock.release()


@app.get("/api/manifest")
async def manifest():return await warehouse("GET","/manifest")
@app.get("/api/metrics")
async def metrics():
    tables=(await manifest())["tables"]
    return [m for m in definitions().values() if m["base_table"] in tables]
@app.get("/api/sessions")
def sessions():return state.sessions()
@app.post("/api/sessions")
def create_session(q:Selection):return state.new_session(q.model_dump())
@app.get("/api/sessions/{s}")
def session(s:str):return state.session(s)

async def run_sql(s,sql,params=None,metric=None):
    state.session(s)
    tables=list((await manifest())["tables"])
    r=await warehouse("POST","/execute",{"sql":sql,"allowed":tables,"params":params or []})
    if "error" in r:raise ValueError(r["error"])
    return state.save_result(s,r|{"sql_params":params or [],"metric":metric})

async def run_metric(s,q):
    m=definitions().get(q.metric_id)
    if not m:raise ValueError("Unknown metric")
    sql,params=compile_metric(m,q,list((await manifest())["tables"]))
    return await run_sql(s,sql,params,{"definition":m,"query":q.model_dump()})

@app.post("/api/sessions/{s}/sql")
async def manual_sql(s:str,q:dict):return await run_sql(s,q["sql"])
@app.post("/api/sessions/{s}/metric")
async def manual_metric(s:str,q:MetricQuery):return await run_metric(s,q)
@app.get("/api/sessions/{s}/results")
def result_list(s:str):return state.results(s)
@app.get("/api/sessions/{s}/results/{r}")
def result(s:str,r:str):return state.result(s,r)
@app.get("/api/sessions/{s}/results/{r}/csv")
def export(s:str,r:str):
    data=state.result(s,r);buf=io.StringIO();writer=csv.writer(buf)
    def cell(v):return "'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v
    writer.writerow([cell(v) for v in data["columns"]]);writer.writerows([[cell(v) for v in row] for row in data["rows"]])
    return StreamingResponse(iter([buf.getvalue()]),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="{r}.csv"'})
@app.post("/api/sessions/{s}/chart")
def make_chart(s:str,q:ChartRequest):return chart(state.result(s,q.result_id),q)


class Message(BaseModel):question:str=Field(min_length=1,max_length=9000)


@app.post("/api/sessions/{s}/messages")
async def message(s:str,q:Message):
    sess=state.session(s);settings=Selection(**sess["settings"])
    if not model_config()["chat"]:raise HTTPException(503,"Configure Gemini chat to use the Data Agent. Document search and SQL work independently.")
    try:
        schema=(await manifest())["tables"]
    except HTTPException:schema={}
    profile={"datasets":list(schema),"tools":["search_documents","inspect_visual_evidence","inspect_result"],
             "metrics":[{"id":m["id"],"name":m["name"]} for m in definitions().values() if m["base_table"] in schema]}
    if schema:profile["tools"]+=["describe_dataset","execute_sql","execute_metric"]
    history=[t for t in sess["turns"] if t["status"]=="done" and t.get("answer")]
    turn=state.start(s,q.question);events=asyncio.Queue(maxsize=60)
    retrieved={};results={};inspected=set();image_calls=[];trace=[]
    async def emit(kind,data):
        trace.append({"type":kind,**data});await events.put((kind,data))

    def preview(r):
        results[r["id"]]=r
        return {k:r[k] for k in ("id","columns","row_count","truncated","snapshot_id","sql","metric") if k in r}|{"rows":r["rows"][:15],"preview_only":len(r["rows"])>15}

    async def dispatch(name,args):
        if name=="search_documents":
            out=await asyncio.to_thread(perform_search,Search(**settings.model_dump(),query=args["query"],top_k=5))
            hits=[]
            for ev in out["results"]:
                retrieved[ev["id"]]=ev
                hits.append({k:ev.get(k) for k in ("id","filename","page_num","element_type","bbox","score")}|
                    {k:(ev.get(k) or "")[:1100] for k in ("raw_text","table_markdown","summary")}|
                    {"has_page":bool(ev.get("page_image_path")),"has_crop":bool(ev.get("crop_image_path"))})
            return {"results":hits,"strategy":out["strategy"],"ranker":out["ranker"],"warning":out.get("warning")}
        if name=="inspect_visual_evidence":
            ident=args.get("evidence_id");kind=args.get("kind")
            if ident not in retrieved or kind not in ("page","crop") or len(image_calls)>=3:
                raise ValueError("Select retrieved evidence and a valid preview; three images per turn")
            ev=retrieved[ident];relative=ev.get(kind+"_image_path")
            if not relative:raise ValueError("Image is not available")
            from .media_ingest import vision_image
            part=await asyncio.to_thread(vision_image,asset_path(evidence_root,relative))
            inspected.add(ident);image_calls.append(ident)
            return VisualToolResult({"evidence_id":ident,"filename":ev["filename"],"page":ev["page_num"],"view":kind},part.inline_data.data,part.inline_data.mime_type)
        if name=="describe_dataset":
            if args.get("table") not in schema:raise ValueError("Unknown table")
            return schema[args["table"]]
        if name=="execute_sql":r=await run_sql(s,args["sql"])
        elif name=="execute_metric":r=await run_metric(s,MetricQuery(**args))
        elif name=="inspect_result":r=state.result(s,args["result_id"])
        elif name=="finish_analysis":
            answer=args.get("answer");ids=list(dict.fromkeys(args.get("evidence_ids",[])));rid=args.get("result_id")
            if not isinstance(answer,str) or not answer.strip() or len(answer)>20000:raise ValueError("Missing valid answer")
            if not set(ids).issubset(retrieved):raise ValueError("Cite only retrieved evidence")
            if any(retrieved[i]["element_type"]=="page_image" and i not in inspected for i in ids):
                raise ValueError("Inspect original page pixels before citing native visual evidence")
            if rid and rid not in results:raise ValueError("Select an executed or inspected result")
            spec=chart(results[rid],ChartRequest(result_id=rid,kind=args["chart_kind"],x=args.get("x"),y=args.get("y"))) if rid and args.get("chart_kind") else None
            return {"answer":answer,"evidence_ids":ids,"result_id":rid,"chart":spec,"retrieved_ids":list(retrieved),
                    "grounding_status":"executed_result" if rid else "cited_sources" if ids else "unverified","trace":trace}
        else:raise ValueError("Unsupported tool")
        await emit("result",{"result_id":r["id"],"row_count":r["row_count"]})
        return preview(r)

    async def work():
        try:
            data=await asyncio.wait_for(run_agent(profile,history,q.question,dispatch,emit,artifacts=state.results(s)[:6]),timeout=180)
            state.finish(turn,"done",data);await events.put(("final",{"turn_id":turn,**data}))
        except asyncio.CancelledError:
            state.finish(turn,"failed",{"error":"Turn cancelled","trace":trace});raise
        except Exception as exc:
            err=str(exc)[:500] if isinstance(exc,(ValueError,RuntimeError)) else "Agent request failed. Check model and quota."
            state.finish(turn,"failed",{"error":err,"trace":trace});await events.put(("error",{"turn_id":turn,"error":err}))
        finally:
            if not asyncio.current_task().cancelling():await events.put(("end",{}))

    async def stream():
        task=asyncio.create_task(work())
        try:
            yield "event: start\ndata: "+json.dumps({"turn_id":turn})+"\n\n"
            while True:
                try:kind,data=await asyncio.wait_for(events.get(),15)
                except asyncio.TimeoutError:yield ": heartbeat\n\n";continue
                if kind=="end":break
                yield "event: "+kind+"\ndata: "+json.dumps(data,ensure_ascii=False,default=str)+"\n\n"
        finally:
            if not task.done():task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

dist=Path(os.getenv("VHIN_FRONTEND","frontend/dist"))
if dist.is_dir():app.mount("/",StaticFiles(directory=dist,html=True),name="workspace")
