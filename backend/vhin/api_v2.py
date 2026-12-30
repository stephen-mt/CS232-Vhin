"""Document-first local API. SQL remains isolated in the read-only warehouse."""
from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager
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
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field, ConfigDict, model_validator

from .documents import DocumentStore, uid, dump
from .extraction import ExtractionRequest, ReviewRequest, new_run, get_run, list_runs, evidence_parts
from .publication import publication_root, read_publication, publish, review, quoted
from .processing import methods, validate_method
from .volume import VOLUME, MAX_BYTES, validate_source, stage, list_sources, inspect_source, read_source, preview_source, export_document, export_path, bundle_status
from . import retrieval, classification
from .workspace import Workspace
from .metrics import compile_metric, compose_metrics, MetricInput, MetricQuery
from .warehouse import guard
from .ontology import Ontology, KINDS, KnowledgeInput, knowledge_record, same_evidence
from .knowledge import KnowledgeStore, PageInput, page_record, available, attach_pages, attach_snippets, snippet_available, snippet_source, document_source, sql_source, catalog_source, attach_domains
from .learning import learn
from .trust import ASSET_KINDS, attach_trust, attach_memberships, domain_members, context_ids, fingerprint
from .context_rank import rank_context, build_context_index, dense_context, RankingProfile
from .charts import ChartRequest, chart
from .agent import AgentFailure, run_agent, VisualToolResult, compact
from .provider import model_config, embedding_model, embed
from .visual_retrieval import enabled, encoder, asset_path, MODEL, FORMAT

WH=os.getenv("VHIN_WAREHOUSE_URL","http://duckdb-worker:8012")
store=DocumentStore(os.getenv("VHIN_DOCUMENT_DB","/tmp/vhin-v3/documents.db"))
state=Workspace(os.getenv("VHIN_SESSIONS_DB","/tmp/vhin-v3/sessions.db"))
uploads=Path(os.getenv("VHIN_UPLOADS","/tmp/vhin-v3/uploads"))
evidence_root=Path(os.getenv("VHIN_EVIDENCE","/tmp/vhin-v3/evidence"))
uploads.mkdir(parents=True,exist_ok=True)
@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(learning_loop()) if os.getenv("VHIN_ONTOLOGY_AUTO_LEARN","off")=="on" else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)

app=FastAPI(title="Vhin document retrieval",lifespan=lifespan)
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
            try:detail=response.json().get("detail","Warehouse request failed")
            except (ValueError,AttributeError):detail="Warehouse request failed"
            raise HTTPException(response.status_code,detail)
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


class IndexRequest(Selection):
    rebuild:bool=False


class SessionSettings(Selection):
    allow_ontology_write:bool=False
    allow_ingest:bool=False
    allow_vision_ingest:bool=False

    @model_validator(mode="after")
    def processing_scope(self):
        if self.allow_vision_ingest and not self.allow_ingest:
            raise ValueError("Enable volume processing before authorizing Gemini enrichment")
        if self.allow_ingest and self.document_ids is not None:
            raise ValueError("Volume processing requires an all-documents conversation")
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


def validate_document_scope(ids):
    if ids is None:
        return
    if len(set(ids)) != len(ids):
        raise ValueError("Select each document once")
    ready={d["id"] for d in store.list_documents() if d["status"]=="ready"}
    if not set(ids).issubset(ready):
        raise ValueError("Document scope must contain only ready documents")


def perform_search(q:Search):
    scope=store.active_ids() if q.document_ids is None else q.document_ids
    validate_document_scope(scope)
    start=time.perf_counter()
    model=vector=None
    if q.ranker!="bm25":
        try:
            model,_,encode=configured_encoder(q.strategy)
            vector=encode(q.query)
        except ValueError:raise
        except Exception as exc:raise ValueError(f"Requested model unavailable ({type(exc).__name__}); no fallback") from exc
    result=retrieval.search(store,q.query,q.strategy,q.ranker,q.top_k,page_aware=q.page_aware,
        document_ids=scope,query_vector=vector,model=model,root=evidence_root if q.strategy=="native" else None)
    result["total_query_ms"]=round((time.perf_counter()-start)*1000,3)
    if not result["candidate_count"]:
        result["warning"]="No eligible evidence for this representation. Select a ready document with extracted text, or use Native visual for original page pixels."
    # Missing enrichment is visible rather than misreported as successful vision.
    if q.strategy=="vision":
        docs=[d for d in store.list_documents() if d["status"]=="ready" and d["id"] in scope]
        missing=[d["filename"] for d in docs if d["strategy"]!="vision" or (d["processing"] or {}).get("vision_missing",0)]
        if missing:
            warning="Vision descriptions are missing or incomplete in: "+", ".join(missing)
            result["warning"]=" ".join(filter(None,[result.get("warning"),warning]))
    return result


@app.get("/api/health")
async def health():
    try:
        wh_info=await warehouse("GET","/health",timeout=3);wh=wh_info["ready"]
    except Exception:wh=False;wh_info={}
    ingestion=store.ingestion_health()
    return {"ready":True,"services":{"documents":True,"warehouse":wh,"ingest":ingestion["state"]=="online"},"ingestion":ingestion,"snapshot_id":wh_info.get("snapshot_id"),"providers":model_config(),
            "native_visual":{"enabled":enabled()},"index":dict(index_status)}


@app.get("/api/documents")
def documents():
    docs=store.list_documents()
    annotations=classification.annotations(store)
    for d in docs:
        d["classification"]=annotations.get(d["id"])
        if d["status"]=="ready":
            d["processing"]=(d.get("processing") or {})|{"markdown_export":bundle_status(VOLUME,d)}
    return docs


def queue_source(name,data,strategy,*,reprocess=False):
    mime=validate_source(name,data)
    validate_method(strategy,mime)
    ident=uid();path=uploads/ident;path.write_bytes(data)
    try:
        out=store.register(ident,name,hashlib.sha256(data).hexdigest(),mime,strategy,reprocess=reprocess)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    # Registration committed; never remove the original of a newly queued job
    # just because a subsequent status lookup fails.
    if out["duplicate"]:
        original=uploads/out["id"]
        try:
            # A repeat upload of byte-identical content can restore a missing
            # source. Never overwrite a present original.
            os.link(path,original)
        except FileExistsError:pass
        finally:path.unlink(missing_ok=True)
    return out|{"strategy":strategy,"status":store.document(out["id"])["status"]}


@app.get("/api/processing/methods")
def processing_methods():return methods()


@app.post("/api/documents")
async def upload(file:UploadFile=File(...),strategy:str=Form("layout")):
    name=Path(file.filename or "").name
    data=await file.read(MAX_BYTES+1)
    return await asyncio.to_thread(queue_source,name,data,strategy)


class VolumeSource(BaseModel):
    name:str=Field(min_length=1,max_length=200)


class VolumePage(VolumeSource):
    page:int=Field(default=1,ge=1,le=60)


class VolumeProcess(VolumeSource):
    sha256:str=Field(pattern=r"^[a-f0-9]{64}$")
    strategy:Literal["pdf_text","layout","ocr","vision","raster"]
    reason:str=Field(default="",max_length=500)


@app.get("/api/volume/files")
def volume_files(offset:int=0):
    return list_sources(VOLUME,store.list_documents(),offset)


@app.post("/api/volume/files")
async def stage_file(file:UploadFile=File(...)):
    data=await file.read(MAX_BYTES+1)
    return await asyncio.to_thread(stage,VOLUME,Path(file.filename or "").name,data)


@app.post("/api/volume/inspect")
def volume_inspect(q:VolumeSource):
    return inspect_source(VOLUME,q.name,store.list_documents())


@app.get("/api/volume/preview")
def volume_preview(name:str,sha256:str,page:int=1):
    return Response(preview_source(VOLUME,name,sha256,page),media_type="image/png",
                    headers={"Cache-Control":"no-store"})


@app.post("/api/volume/process")
def volume_process(q:VolumeProcess):
    data,_,digest=read_source(VOLUME,q.name)
    if digest!=q.sha256:raise ValueError("Inbox source changed; inspect the current file first")
    return queue_source(q.name,data,q.strategy)


@app.post("/api/documents/{ident}/markdown")
def create_markdown(ident:str):
    try:
        result=export_document(VOLUME,evidence_root,store,ident)
    except (OSError,ValueError) as exc:
        if store.document(ident)["status"]=="ready":
            store.record_export(ident,{"status":"failed","error":type(exc).__name__})
        raise ValueError("Markdown export unavailable: "+str(exc)[:180]) from exc
    store.record_export(ident,result)
    return result


@app.get("/api/documents/{ident}/markdown")
def download_markdown(ident:str):
    d=store.document(ident);path=export_path(VOLUME,ident)
    if d["status"]!="ready" or bundle_status(VOLUME,d,store.document_evidence(ident),verify=True)["status"]!="ready":
        raise ValueError("Markdown bundle is missing or incomplete; repair it from Documents")
    return FileResponse(path,media_type="text/markdown",filename=d["filename"]+".md")


@app.post("/api/documents/{ident}/retry")
def retry(ident:str):
    d=store.document(ident)
    if d["status"]=="failed":
        path=uploads/ident
        if not path.is_file():raise ValueError("Original file is missing. Upload the same file again, then retry.")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=d["sha256"]:raise ValueError("Original file changed. Restore the original bytes before retrying.")
        validate_method(d["strategy"],d["mime"])
    store.retry(ident);return {"queued":True}
class ReprocessRequest(BaseModel):
    strategy:Literal["pdf_text","layout","ocr","vision","raster"]|None=None


@app.post("/api/documents/{ident}/reprocess")
def reprocess_document(ident:str,q:ReprocessRequest):
    d=store.document(ident)
    if d["status"]!="ready":raise ValueError("Reprocess a ready version; retry a failed job instead")
    data=asset_path(uploads,ident).read_bytes()
    if hashlib.sha256(data).hexdigest()!=d["sha256"]:raise ValueError("Original source changed; restore the original bytes")
    return queue_source(d["filename"],data,q.strategy or d["strategy"],reprocess=True)


@app.post("/api/documents/{ident}/activate")
def activate_document(ident:str):
    store.activate(ident)
    return store.document(ident)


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
@app.post("/api/index/coverage")
def index_coverage(q:Selection):
    scope=store.active_ids() if q.document_ids is None else q.document_ids
    validate_document_scope(scope)
    model=None
    if q.ranker=="maxsim" and enabled():
        # Do not download/load a native checkpoint merely to render a badge.
        if encoder.cache_info().currsize:model=encoder().identity
        else:
            revision=os.getenv("VHIN_VISUAL_REVISION","main")
            if len(revision)==40 and all(c in "0123456789abcdef" for c in revision):
                model=f"{os.getenv('VHIN_VISUAL_MODEL',MODEL)}@{revision}/{FORMAT}"
    elif q.ranker!="bm25":model=embedding_model()
    return retrieval.coverage(store,q.strategy,q.ranker,model,scope)


@app.post("/api/index")
def build_index(q:IndexRequest):
    scope=store.active_ids() if q.document_ids is None else q.document_ids
    validate_document_scope(scope)
    if q.ranker=="bm25":raise ValueError("BM25 index is created during ingestion")
    if not index_lock.acquire(False):raise HTTPException(409,"An index is already being built")
    index_status.clear();index_status.update(state="indexing",strategy=q.strategy,error=None)
    try:
        model,encode,_=configured_encoder(q.strategy)
        result=retrieval.index(store,q.strategy,model,encode,root=evidence_root,document_ids=scope,cache={},rebuild=q.rebuild)
        index_status.update(state="ready",**result)
        return result
    except Exception as exc:
        index_status.update(state="failed",error=type(exc).__name__)
        raise HTTPException(422,str(exc) if isinstance(exc,ValueError) else f"Index failed ({type(exc).__name__}); check model, checkpoint and quota") from exc
    finally:index_lock.release()


def extraction_status(run):
    publication=read_publication(publication_root(),run["id"])
    return run|{"publication":{k:v for k,v in publication.items() if k!="tables"} if publication else None}


@app.get("/api/classifications")
def classifications():return classification.list_runs(store)


@app.post("/api/classifications")
def start_classification(q:classification.ClassificationRequest):
    if not model_config()["chat"]:
        raise HTTPException(503,"Configure Gemini chat for document classification")
    model=os.getenv("GEMINI_MODEL")
    if not model:raise ValueError("Configure a specific Gemini model")
    return classification.new_run(store,q,model)


@app.get("/api/classifications/{ident}")
def classification_run(ident:str):return classification.get_run(store,ident)


@app.get("/api/extractions")
def extractions():return [extraction_status(r) for r in list_runs(store)]


@app.post("/api/extractions")
def start_extraction(q:ExtractionRequest):
    if not model_config()["chat"]:
        raise HTTPException(503,"Configure Gemini chat for information extraction")
    model=os.getenv("GEMINI_MODEL")
    if not model:raise ValueError("Configure a specific Gemini model")
    return extraction_status(new_run(store,q,model))


@app.get("/api/extractions/{ident}")
def extraction(ident:str):return extraction_status(get_run(store,ident))


@app.get("/api/extractions/{ident}/review/{document_id}/sources")
def review_sources(ident:str,document_id:str):
    run=get_run(store,ident)
    if document_id not in run["request"]["document_ids"]:raise ValueError("Document outside extraction scope")
    rows=[]
    for e in store.document_evidence(document_id,reading_order=True):
        parts={kind:content for (_,kind),content in evidence_parts([e],run["request"]["include_visual"]).items()}
        if parts:rows.append({"id":e["id"],"page_num":e["page_num"],"element_type":e["element_type"],"representations":parts})
    return rows


@app.post("/api/extractions/{ident}/review/{document_id}")
def review_extraction(ident:str,document_id:str,q:ReviewRequest):
    return extraction_status(review(publication_root(),store,ident,document_id,q))


@app.post("/api/extractions/{ident}/publish")
def publish_extraction(ident:str):
    return publish(publication_root(),ident,store)


@app.get("/api/manifest")
async def manifest():return await warehouse("GET","/manifest")


async def ontology_for(document_ids=None, *, require_warehouse=False, include_context=True):
    try:
        current=await manifest()
        unavailable=False
    except HTTPException:
        if require_warehouse:raise
        current={}
        unavailable=True
    if document_ids is not None:
        scope=set(document_ids)
        current=current|{"tables":{name:meta for name,meta in current.get("tables",{}).items()
                    if not meta.get("publication_id") or set(meta["source_document_ids"]).issubset(scope)}}
    def assemble():
        from functools import lru_cache
        catalog=Ontology(current,store.list_documents(),document_ids=document_ids)
        if include_context:
            memory=KnowledgeStore(state)
            active_ids=set(store.active_ids()) if document_ids is None else set(document_ids)
            evidence=lru_cache(maxsize=4096)(store.evidence)
            receipts=lru_cache(maxsize=4096)(state.result)
            catalog.attach_classifications(classification.annotations(store),evidence)
            attach_domains(catalog,memory.domains())
            attach_memberships(catalog,memory.memberships())
            attach_trust(catalog,memory.trust_records())
            if document_ids is None:
                for n in catalog.nodes.values():
                    if n["kind"]=="document" and n["document_id"] not in active_ids and not n.get("context_excluded"):
                        n["context_excluded"]="historical_document"
            attach_pages(catalog,memory.pages(effective=True),evidence,active_ids)
            attach_snippets(catalog,memory.snippets(active_only=True),evidence,receipts,active_ids,memory.sql_origins())
            # Legacy records from M7 may link to managed Pages/snippets.
            catalog.attach_knowledge(state.knowledge(),evidence,active_ids=active_ids)
        if unavailable: catalog.warnings.append("Warehouse unavailable; only document assets are shown.")
        return catalog
    return await asyncio.to_thread(assemble)


@app.get("/api/ontology")
async def ontology(query:str="",kind:str|None=None,limit:int=50,offset:int=0,domain_id:str|None=None):
    catalog=await ontology_for()
    return catalog.lookup(query,kind,limit,offset,eligible_ids=domain_members(catalog,domain_id) if domain_id else None)|{"warnings":catalog.warnings,
            "counts":{k:sum(n["kind"]==k for n in catalog.nodes.values()) for k in KINDS},
            "relationship_count":len(catalog.relationships)}


@app.get("/api/ontology/assets/{ident}")
async def ontology_asset(ident:str):
    return (await ontology_for()).get(ident)


class KnowledgeUpdate(KnowledgeInput):
    revision:int=Field(ge=1)


@app.get("/api/ontology/knowledge")
async def knowledge():
    catalog=await ontology_for()
    return [r|{"active":"knowledge:"+r["id"] in catalog.nodes} for r in state.knowledge()]


@app.post("/api/ontology/knowledge")
async def create_knowledge(q:KnowledgeInput):
    catalog=await ontology_for()
    return state.save_knowledge(knowledge_record(q,catalog,store.evidence))


@app.put("/api/ontology/knowledge/{ident}")
async def update_knowledge(ident:str,q:KnowledgeUpdate):
    catalog=await ontology_for()
    data=KnowledgeInput.model_validate(q.model_dump(exclude={"revision"}))
    return state.save_knowledge(knowledge_record(data,catalog,store.evidence),ident,q.revision)


@app.delete("/api/ontology/knowledge/{ident}")
def delete_knowledge(ident:str,revision:int):
    state.delete_knowledge(ident,revision)
    return {"deleted":True}


class PageUpdate(PageInput):
    revision: int = Field(ge=1)


class PageTransition(BaseModel):
    revision: int = Field(ge=1)
    action: Literal["publish","certify","archive"]


@app.get("/api/ontology/pages")
async def ontology_pages():
    catalog = await ontology_for()
    return [p | {"available":available(p,catalog,store.evidence,set(store.active_ids()))} for p in KnowledgeStore(state).pages()]


@app.post("/api/ontology/pages")
async def create_page(q:PageInput):
    return KnowledgeStore(state).create_page(page_record(q,await ontology_for(),store.evidence))


@app.put("/api/ontology/pages/{ident}")
async def edit_page(ident:str,q:PageUpdate):
    data = PageInput.model_validate(q.model_dump(exclude={"revision"}))
    if "page:"+ident in data.related_page_ids: raise ValueError("A Page cannot relate to itself")
    return KnowledgeStore(state).edit_page(ident,q.revision,page_record(data,await ontology_for(),store.evidence))


@app.post("/api/ontology/pages/{ident}/transition")
async def transition_page(ident:str,q:PageTransition):
    memory = KnowledgeStore(state)
    history = memory.page_history(ident)
    if not history or history[0]["revision"] != q.revision:
        raise ValueError("Page revision changed; refresh")
    if q.action != "archive" and not available(history[0],await ontology_for(),store.evidence,set(store.active_ids())):
        raise ValueError("Page references are no longer available")
    return memory.transition(ident,q.revision,q.action)


@app.get("/api/ontology/pages/{ident}/history")
def page_history(ident:str):
    history = KnowledgeStore(state).page_history(ident)
    if not history: raise KeyError(ident)
    return history


class SnippetReview(BaseModel):
    state: Literal["active","rejected","pending"]


@app.get("/api/ontology/snippets")
async def ontology_snippets():
    catalog=await ontology_for()
    memory=KnowledgeStore(state)
    active_ids=set(store.active_ids())
    origins=memory.sql_origins()
    return [r | {"available":"snippet:"+r["id"] in catalog.nodes,
                 "source_valid":snippet_source(r,catalog,store.evidence,state.result,active_ids,origins) is not None}
            for r in memory.snippets()]


@app.get("/api/ontology/snippets/{ident}/source")
async def ontology_snippet_source(ident:str):
    memory=KnowledgeStore(state)
    row=next((r for r in memory.snippets() if r["id"]==ident),None)
    if not row: raise KeyError(ident)
    source=snippet_source(row,await ontology_for(),store.evidence,state.result,set(store.active_ids()),memory.sql_origins())
    if source is None: raise ValueError("The source is no longer available in the active scope")
    # SQL statement and receipt metadata, not query rows or parameter values.
    return {k:v for k,v in source.items() if k!="source_assets"}


@app.post("/api/ontology/snippets/{ident}/review")
async def review_ontology_snippet(ident:str,q:SnippetReview):
    memory=KnowledgeStore(state)
    if q.state=="active":
        row=next((r for r in memory.snippets() if r["id"]==ident),None)
        if not row: raise KeyError(ident)
        if not snippet_source(row,await ontology_for(),store.evidence,state.result,set(store.active_ids()),memory.sql_origins()):
            raise ValueError("Review requires a live source with the exact quote")
    return memory.review_snippet(ident,q.state)


class LearnRequest(BaseModel):
    source_kind: Literal["document","sql","catalog"]
    source_id: str
    session_id: str | None = None
    authorize_model: bool = False


def learning_source(q,catalog):
    if q.source_kind=="catalog": return catalog_source(catalog,q.source_id)
    if q.source_kind == "document":
        ev = store.evidence(q.source_id)
        if ev["document_id"] not in store.active_ids():
            raise ValueError("Select evidence from an active document")
        return document_source(ev)
    if not q.session_id:
        raise ValueError("Select a saved SQL receipt and its session")
    return sql_source(q.session_id,state.result(q.session_id,q.source_id))


def learning_source_allowed(source,catalog):
    refs=set(source.get("source_assets",[]))|{"document:"+e["document_id"] for e in source["evidence_links"]}
    if any(i not in catalog.nodes or catalog.nodes[i].get("context_excluded") for i in refs): return False
    bound=source.get("bound_snapshot")
    return not bound or (bound==catalog.snapshot_id if source["source_kind"]=="sql" else bound in (catalog.snapshot_id,catalog.base_snapshot_id))


@app.post("/api/ontology/learn")
async def learn_source(q:LearnRequest):
    if not q.authorize_model:
        raise ValueError("Authorize sending the source excerpt to the configured model")
    if not model_config()["chat"]:
        raise ValueError("Configure Gemini chat before learning")
    catalog=await ontology_for()
    source=learning_source(q,catalog)
    if not learning_source_allowed(source,catalog):
        raise ValueError("Source is deprecated, missing, or belongs to an older snapshot")
    return await asyncio.to_thread(learn,KnowledgeStore(state),catalog,source,retry=True)


@app.get("/api/ontology/learning-runs")
def ontology_learning_runs():
    return KnowledgeStore(state).learning_runs()


async def learning_cycle():
    # Opt-in process-wide. Limit calls per cycle; no parallel provider flood.
    memory = KnowledgeStore(state)
    catalog = await ontology_for()
    attempted = 0
    def document_sources():
        for docid in store.active_ids():
            for ev in store.document_evidence(docid):
                if ev.get("raw_text") or ev.get("table_markdown"):
                    yield document_source(ev)
    def sql_sources():
        for sid, receipt in state.recent_receipts():
            try: yield sql_source(sid,receipt)
            except ValueError: continue
    def catalog_sources():
        for ident,n in catalog.nodes.items():
            if n["kind"] in ("dataset","metric","concept") and not n.get("context_excluded"):
                yield catalog_source(catalog,ident)
    from itertools import zip_longest
    sources=(source for pair in zip_longest(sql_sources(),catalog_sources(),document_sources()) for source in pair if source is not None)
    for source in sources:
        if attempted >= 5 or memory.pending_count() >= 500: break
        if not learning_source_allowed(source,catalog): continue
        try:
            result = await asyncio.to_thread(learn,memory,catalog,source)
            if result["status"] == "done": attempted += 1
        except ValueError:
            attempted += 1


async def learning_loop():
    while True:
        try:
            if model_config()["chat"]: await learning_cycle()
        except Exception:
            # Background error is visible per source when a learning run exists.
            import logging
            logging.getLogger(__name__).exception("Ontology learning cycle failed")
        await asyncio.sleep(60)


@app.get("/api/metrics")
async def metrics():
    return list((await ontology_for([],require_warehouse=True,include_context=False)).metrics.values())


@app.get("/api/sessions")
def sessions():return state.sessions()


@app.post("/api/sessions")
def create_session(q:SessionSettings):
    validate_document_scope(q.document_ids)
    return state.new_session(q.model_dump())


@app.get("/api/sessions/{s}")
def session(s:str):return state.session(s)


@app.delete("/api/sessions/{s}")
def delete_session(s: str):
    if not state.delete_session(s):
        raise HTTPException(409, "Wait for the running response to finish or stop it before deleting this conversation.")
    return {"deleted": True}


async def run_sql(s,sql,params=None,metric=None,catalog=None,metric_inputs=None):
    sess=state.session(s)
    if catalog is None:
        catalog=await ontology_for(sess["settings"].get("document_ids"),require_warehouse=True,include_context=False)
    if not catalog.snapshot_id or not catalog.tables:
        raise ValueError("Warehouse is unavailable or contains no datasets")
    _,used=guard(sql,list(catalog.tables))
    r=await warehouse("POST","/execute",{"sql":sql,"allowed":used,
        "params":params or [],"expected_snapshot_id":catalog.snapshot_id})
    if "error" in r:raise ValueError(r["error"])
    if r.get("snapshot_id")!=catalog.snapshot_id:
        raise ValueError("Snapshot changed during execution; start a new query")
    return state.save_result(s,r|{"sql_params":params or [],"metric":metric,
        "analysis_kind":"standard_metric" if metric else "custom_sql",
        **({"metric_inputs":metric_inputs} if metric_inputs else {})})


async def run_metric(s,q,catalog=None,on_sql=None):
    if catalog is None:catalog=await ontology_for(state.session(s)["settings"].get("document_ids"),require_warehouse=True,include_context=False)
    m=catalog.metric(q.metric_id)
    sql,params=compile_metric(m,q,list(catalog.tables))
    if on_sql:await on_sql("sql",{"sql":sql,"sql_params":params,"metric":m["name"]})
    return await run_sql(s,sql,params,{"definition":m,"query":q.model_dump(),
        "ontology_id":"metric:"+q.metric_id},catalog=catalog)


class SQLQuery(BaseModel):
    sql:str=Field(min_length=1,max_length=18000)


class AgentSQLQuery(SQLQuery):
    model_config=ConfigDict(extra="forbid")
    metric_inputs:list[MetricInput]=Field(default_factory=list,max_length=4)


@app.post("/api/sessions/{s}/sql")
async def manual_sql(s:str,q:SQLQuery):return await run_sql(s,q.sql)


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


class Message(BaseModel):
    question:str=Field(min_length=1,max_length=9000)


class CatalogSearch(BaseModel):
    query:str=Field(default="",max_length=500)
    kind:Literal["domain","dataset","metric","concept","document","knowledge","page","snippet"]|None=None
    offset:int=Field(default=0,ge=0)
    domain_id:str|None=None


class ContextSearch(CatalogSearch):
    ranker: Literal["auto","bm25","authority","hybrid"] = "authority"
    limit: int = Field(default=10,ge=1,le=100)
    profile: RankingProfile | None = None
    actor: Literal["local","mcp"] = "local"


@app.get("/api/ontology/ranking")
def ranking_profile():
    return KnowledgeStore(state).ranking_profile()


@app.put("/api/ontology/ranking")
def update_ranking_profile(q:RankingProfile):
    return KnowledgeStore(state).save_ranking_profile(q)


async def retrieve_context(catalog,memory,query,kind,limit,offset,ranker,profile,domain_id=None):
    dense=None
    requested=ranker
    warning=None
    if ranker=="auto": ranker="hybrid" if embedding_model() else "authority"
    if ranker=="hybrid" and query.strip():
        try:
            dense=await asyncio.to_thread(dense_context,memory,catalog,query,embedding_model(),lambda t:embed(t,query=True),kind,domain_id)
        except (ValueError,RuntimeError,httpx.HTTPError) as exc:
            if requested!="auto": raise ValueError("Hybrid context unavailable: "+str(exc)[:200]) from exc
            warning="Hybrid unavailable; used lexical authority ("+type(exc).__name__+"). Build the context index and check provider configuration."
            ranker="authority"
        except Exception as exc:
            # Provider SDK errors need not be HTTPX errors. Never invent embeddings.
            if requested!="auto": raise ValueError("Hybrid context provider failed ("+type(exc).__name__+")") from exc
            warning="Hybrid provider failed; used lexical authority ("+type(exc).__name__+")."
            ranker="authority"
    if requested=="auto" and not embedding_model():
        warning="No embedding model configured; used lexical authority."
    result=await asyncio.to_thread(rank_context,catalog,query,kind,limit,offset,method=ranker,dense=dense,
                                   feedback=memory.feedback_counts(catalog),profile=profile,domain_id=domain_id,usage=memory.citation_usage(catalog))
    return result|{"requested_ranker":requested,**({"warning":warning} if warning else {})}


@app.post("/api/ontology/context-search")
async def search_context(q:ContextSearch):
    catalog=await ontology_for()
    memory=KnowledgeStore(state)
    result=await retrieve_context(catalog,memory,q.query,q.kind,q.limit,q.offset,q.ranker,q.profile or memory.ranking_profile(),q.domain_id)
    return result|{"search_id":memory.record_search(q.actor,q.query,result,catalog)}


class ContextFeedback(BaseModel):
    search_id: str
    asset_id: str
    rating: Literal["helpful","unhelpful","cited"]
    actor: Literal["local","mcp"] = "local"


@app.post("/api/ontology/feedback")
def ontology_feedback(q:ContextFeedback):
    return KnowledgeStore(state).submit_feedback(q.search_id,q.asset_id,q.rating,actor=q.actor)


@app.get("/api/ontology/domains")
async def ontology_domains():
    catalog=await ontology_for()
    return [catalog.get(n["id"])|{"member_count":len(domain_members(catalog,n["id"]))-1}
            for n in catalog.nodes.values() if n["kind"]=="domain"]


class DomainCreate(BaseModel):
    title: str = Field(min_length=1,max_length=200)
    description: str = Field(default="",max_length=2000)
    parent_id: str | None = None
    asset_ids: list[str] = Field(default_factory=list,max_length=50)


@app.post("/api/ontology/domains")
async def create_ontology_domain(q:DomainCreate):
    return KnowledgeStore(state).create_domain(q.title,q.description,q.parent_id,q.asset_ids,await ontology_for())


class AssetTrustUpdate(BaseModel):
    state:Literal["certified","deprecated","unreviewed"]
    reason:str=Field(min_length=1,max_length=1000)
    expected_version:str=Field(pattern=r"^[a-f0-9]{64}$")


@app.get("/api/ontology/assets/{ident}/trust")
async def get_asset_trust(ident:str):
    catalog=await ontology_for()
    version=fingerprint(catalog,ident)
    node=catalog.nodes[ident]
    return {"asset_id":ident,"version":version,"trust":node.get("trust",{"state":"unreviewed"}),
            "context_excluded":node.get("context_excluded"),"history":KnowledgeStore(state).trust_records(ident)}


@app.put("/api/ontology/assets/{ident}/trust")
async def update_asset_trust(ident:str,q:AssetTrustUpdate):
    catalog=await ontology_for()
    if q.state=="certified" and catalog.nodes.get(ident,{}).get("context_excluded")=="deprecated_dependency":
        raise ValueError("Resolve deprecated dependencies before certification")
    return KnowledgeStore(state).set_trust(catalog,ident,q.state,q.reason,q.expected_version)


class DomainMembership(BaseModel):
    asset_id:str
    assigned:bool


@app.put("/api/ontology/domains/{ident}/membership")
async def update_domain_membership(ident:str,q:DomainMembership):
    return KnowledgeStore(state).set_membership(await ontology_for(),ident,q.asset_id,q.assigned)


@app.get("/api/ontology/manager")
async def ontology_manager():
    catalog=await ontology_for()
    memory=KnowledgeStore(state)
    pages=memory.pages()
    snippets=memory.snippets()
    usage=memory.usage()
    groups={}
    for ident,node in catalog.nodes.items():
        if node.get("concept_key") and node.get("domain_id"):
            key=(node["domain_id"],node["concept_key"])
            groups.setdefault(key,[]).append({"id":ident,"title":node["title"],"kind":node["kind"],"state":node.get("state")})
    domain_health=[]
    for ident,node in catalog.nodes.items():
        if node["kind"]!="domain": continue
        members=domain_members(catalog,ident)-{ident}
        active=members & context_ids(catalog)
        domain_health.append({"id":ident,"title":node["title"],"parent_id":node.get("parent_id"),
            "members":len(members),"eligible":len(active),
            "pages":sum(catalog.nodes[i]["kind"]=="page" for i in active),
            "snippets":sum(catalog.nodes[i]["kind"]=="snippet" for i in active),
            "cited":sum(usage["assets"].get(i,{}).get("cited",0) for i in members)})
    return {"domain_health":domain_health,"counts":{"domains":sum(n["kind"]=="domain" for n in catalog.nodes.values()),
             "pages":len(pages),"drafts":sum(p["state"]=="draft" for p in pages),
             "active_snippets":sum("snippet:"+r["id"] in catalog.nodes for r in snippets),
             "pending_snippets":sum(r["state"]=="pending" for r in snippets),
             "inactive_snippets":sum(r["state"]=="active" and "snippet:"+r["id"] not in catalog.nodes for r in snippets)},
            "auto_learn":os.getenv("VHIN_ONTOLOGY_AUTO_LEARN","off")=="on",
            "usage":usage,"possible_conflicts":[{"domain_id":k[0],"concept_key":k[1],"assets":v}
                for k,v in groups.items() if len(v)>1],
            "learned_only":[{"domain_id":k[0],"concept_key":k[1],"assets":v} for k,v in groups.items() if all(a["kind"]=="snippet" for a in v)],
            "learning_runs":memory.learning_runs()[:50]}


@app.post("/api/ontology/context-index")
async def context_index():
    catalog = await ontology_for()
    return await asyncio.to_thread(build_context_index,KnowledgeStore(state),catalog,embedding_model(),embed)


class DocumentSearch(BaseModel):
    query:str=Field(min_length=1,max_length=2000)
    document_id:str|None=None
    document_ids:list[str]|None=Field(default=None,max_length=500)
    top_k:int=Field(default=5,ge=1,le=20)

    @model_validator(mode="after")
    def scope(self):
        if self.document_id is not None and self.document_ids is not None:
            raise ValueError("Use document_id or document_ids, not both")
        return self


class ResultRead(BaseModel):
    result_id:str
    offset:int=Field(default=0,ge=0,le=500)


class LinkedEvidenceRead(BaseModel):
    asset_id:str
    evidence_id:str


class ExtractionEvidenceRead(BaseModel):
    asset_id:str
    document_id:str
    field_name:str


class EvidenceRead(BaseModel):
    evidence_id:str
    representation:Literal["text","table","vision","chart"]
    offset:int=Field(default=0,ge=0,le=40000)


class Finish(BaseModel):
    model_config=ConfigDict(extra="forbid")
    answer:str=Field(min_length=1,max_length=20000)
    evidence_ids:list[str]=Field(default_factory=list,max_length=25)
    ontology_ids:list[str]=Field(default_factory=list,max_length=15)
    result_id:str|None=None
    completion:Literal["complete","partial"]="complete"
    chart_kind:Literal["table","bar","line","pie","donut","scatter","kpi"]|None=None
    x:str|None=None
    y:str|None=None
    unstructured:bool=False


@app.post("/api/sessions/{s}/messages")
async def message(s:str,q:Message):
    sess=state.session(s);settings=SessionSettings(**sess["settings"])
    if not q.question.strip():raise ValueError("Enter a question")
    if not model_config()["chat"]:raise HTTPException(503,"Configure Gemini chat to use the Data Agent. Document search and SQL work independently.")
    catalog=await ontology_for(settings.document_ids)
    active_document_ids=set(store.active_ids())
    profile={"snapshot_id":catalog.snapshot_id,
             "asset_counts":{k:sum(n["kind"]==k for n in catalog.nodes.values()) for k in KINDS},
             "known_assets":[{"id":n["id"],"title":n["title"]} for n in catalog.nodes.values()
                             if n["kind"] in {"metric","dataset"} and not n.get("context_excluded")][:24],
             "tools":["ontology_search","ontology_list_domains","ontology_submit_feedback","ontology_get_asset","ontology_read_evidence","ontology_read_sql_source","ontology_read_catalog_source","search_documents","inspect_document_evidence","inspect_visual_evidence","inspect_result"]}
    previous = sess["turns"][-1] if sess["turns"] else None
    if previous and previous["status"] in {"failed", "partial"}:
        profile["unfinished_question"] = previous["question"]
    if settings.allow_ontology_write:profile["tools"].append("ontology_create_page")
    if catalog.tables:profile["tools"].append("execute_sql")
    if catalog.metrics:profile["tools"].append("execute_metric")
    if any(t.get("publication_id") for t in catalog.tables.values()):profile["tools"].append("read_extracted_field_evidence")
    if settings.allow_ingest:
        profile["tools"].extend(["list_volume_files","inspect_volume_source","queue_document_processing","document_processing_status","export_document_markdown"])
        if settings.allow_vision_ingest:profile["tools"].append("inspect_volume_page")
    history=[t for t in sess["turns"] if t["status"]=="done" and t.get("answer")]
    turn=state.start(s,q.question);events=asyncio.Queue(maxsize=60)
    retrieved={};seen_evidence={};results={};inspected=set();image_calls=[];observed_assets={};trace=[];observed_sources={};jobs={};queued_count=0
    executed_ids = []
    memory = KnowledgeStore(state)
    context_actor = "session:"+s
    context_searches = {}
    context_profile=memory.ranking_profile()

    async def emit(kind,data):
        trace.append({"type":kind,**data})
        # The same activity is visible to the live stream and a later session
        # reload. No provider thought parts or unvalidated answer text are stored.
        state.checkpoint(turn,{"trace":trace})
        await events.put((kind,data))

    def preview(r,offset=0):
        # Preserve only actual rows, bounded to provider context.
        if offset and offset>=len(r["rows"]):raise ValueError("Result offset is outside the stored rows")
        payload={k:r[k] for k in ("id","columns","row_count","truncated","snapshot_id","sql","sql_params",
                   "metric","metric_inputs","analysis_kind","sanity_warnings","tables") if k in r}|{"rows":r["rows"][offset:offset+15], "offset":offset,
                   "stored_rows":len(r["rows"]), "preview_only":offset>0 or len(r["rows"])>15 or r["truncated"]}
        out=compact(payload)
        if "error" not in out:
            next_offset=offset+len(out["rows"])
            out["next_offset"]=next_offset if next_offset<len(r["rows"]) and next_offset>offset else None
            if not out["rows"] and offset<len(r["rows"]):
                return {"error":"Rows exceed the tool context limit; narrow the SQL projection."}
            results[r["id"]]=r
            if r.get("metric") and r["snapshot_id"]==catalog.snapshot_id:
                metric_id=r["metric"].get("ontology_id")
                if metric_id in catalog.nodes and r["metric"].get("definition")==catalog.nodes[metric_id].get("definition"):
                    # The response includes this exact metric definition.
                    observed_assets[metric_id]={
                        "id":metric_id,"kind":"metric","title":r["metric"]["definition"]["name"],
                        "description":r["metric"]["definition"]["description"],
                        "definition":r["metric"]["definition"],"source":"executed metric definition",
                        "snapshot_id":r["snapshot_id"],
                    }
        return out

    def evidence_preview(ev):
        return {k:ev.get(k) for k in ("id","document_id","filename","page_num","element_type","bbox","score")} | {
            k:(ev.get(k) or "")[:700] for k in ("raw_text","table_markdown","summary")} | {
            "has_page":bool(ev.get("page_image_path")),"has_crop":bool(ev.get("crop_image_path")),"has_chart_data":bool(ev.get("chart_data"))}

    def job_status(ident):
        d=store.document(ident);report=d.get("processing") or {}
        return {k:d[k] for k in ("id","filename","strategy","status","stage","progress","error","pages")}|{
            "markdown":bundle_status(VOLUME,d) if d["status"]=="ready" else {"status":"not_exported"},
            "quality":report.get("quality")}

    def remember_job(ident, **receipt):
        jobs[ident]=jobs.get(ident,{})|job_status(ident)|receipt
        state.checkpoint(turn,{"processing_jobs":list(jobs.values())})
        return jobs[ident]

    async def mutation(fn, on_success):
        # Worker threads cannot be cancelled. Keep a durable receipt even when
        # the surrounding model turn times out or the client disconnects.
        task=asyncio.create_task(asyncio.to_thread(fn))
        try:
            result=await asyncio.shield(task)
        except asyncio.CancelledError:
            try: on_success(await task)
            except Exception: pass  # no successful mutation to acknowledge
            raise
        on_success(result)
        return result

    async def dispatch(name,args):
        nonlocal queued_count
        if name in ("list_volume_files","inspect_volume_source","queue_document_processing","document_processing_status","export_document_markdown","inspect_volume_page"):
            if not settings.allow_ingest:raise ValueError("Enable volume processing in an all-documents conversation")
            if name=="list_volume_files":
                return compact(await asyncio.to_thread(volume_files,args.get("offset",0)))
            if name=="inspect_volume_source":
                info=await asyncio.to_thread(volume_inspect,VolumeSource(**args))
                if not settings.allow_vision_ingest:
                    for method in info["methods"]:
                        if method["value"]=="vision":
                            method.update(available=False,unavailable_reason="Not authorized for this conversation")
                out=compact(info)
                if "error" not in out:observed_sources[info["name"]]=info["sha256"]
                return out
            if name=="inspect_volume_page":
                if not settings.allow_vision_ingest:raise ValueError("Sending preview pixels to Gemini is not authorized")
                src=VolumePage(**args)
                digest=observed_sources.get(src.name)
                if not digest:raise ValueError("Inspect the source first")
                if len(image_calls)>=3:raise ValueError("Three image previews per turn")
                page=src.page
                pixels=await asyncio.to_thread(preview_source,VOLUME,src.name,digest,page)
                image_calls.append(src.name)
                return VisualToolResult({"name":src.name,"sha256":digest,"page":page},pixels,"image/png")
            if name=="queue_document_processing":
                request=VolumeProcess(**args)
                if observed_sources.get(request.name)!=request.sha256:
                    raise ValueError("Inspect the inbox source with matching SHA-256 before choosing a method")
                if request.strategy=="vision" and not settings.allow_vision_ingest:
                    raise ValueError("Gemini visual enrichment is not authorized in this conversation")
                if not request.reason.strip():raise ValueError("Explain why this processing method fits the file and task")
                if queued_count>=5:raise ValueError("At most five queue requests per turn; continue in a later turn")
                queued_count+=1
                result=await mutation(lambda:volume_process(request),
                    lambda r:remember_job(r["id"],reason=request.reason,duplicate=r["duplicate"]))
                return jobs[result["id"]]
            ident=args.get("document_id")
            if name=="document_processing_status":
                return remember_job(ident)
            if ident not in jobs and "document:"+str(ident) not in observed_assets:
                raise ValueError("Inspect the registered document or processing job first")
            return await mutation(lambda:create_markdown(ident),lambda _:remember_job(ident))
        if name=="ontology_search":
            request=CatalogSearch(**args)
            result = await retrieve_context(catalog,memory,request.query,request.kind,10,request.offset,context_profile.agent_ranker,context_profile,request.domain_id)
            result=compact(result)
            if "error" in result: return result
            search_id=memory.record_search(context_actor,request.query,result,catalog)
            context_searches[search_id]={r["id"] for r in result["results"]}
            return result|{"search_id":search_id}
        if name=="ontology_list_domains":
            return compact({"results":[catalog._summary(n) | {"parent_id":n.get("parent_id")}
                            for n in catalog.nodes.values() if n["kind"]=="domain"]})
        if name=="ontology_submit_feedback":
            request=ContextFeedback(**args)
            if request.rating=="cited": raise ValueError("Citations are recorded only from the validated final answer")
            if request.asset_id not in context_searches.get(request.search_id,set()):
                raise ValueError("Feedback must reference context returned in this turn")
            return memory.submit_feedback(request.search_id,request.asset_id,request.rating,actor=context_actor)
        if name=="ontology_create_page":
            if not settings.allow_ontology_write:
                raise ValueError("Enable draft Page authoring in conversation settings")
            request=PageInput(**args)
            if not (set(request.asset_ids)|set(request.source_asset_ids)|set(request.related_page_ids)).issubset(observed_assets) or not set(request.evidence_ids).issubset(seen_evidence):
                raise ValueError("Inspect linked assets or evidence before drafting a Page")
            return memory.create_page(page_record(request,catalog,store.evidence))
        if name=="ontology_get_asset":
            ident=args.get("asset_id")
            out=compact(catalog.get(ident,tool_view=True))
            if "error" not in out:observed_assets[ident]=out
            return out
        if name=="ontology_read_catalog_source":
            asset=observed_assets.get(args.get("asset_id"),{})
            if asset.get("kind")!="snippet" or asset.get("source_kind")!="catalog":
                raise ValueError("Inspect a catalog-source snippet first")
            source=catalog_source(catalog,asset["source_id"])
            if source["source_digest"]!=asset["source_digest"] or asset["quote"] not in source["text"]:
                raise ValueError("Catalog source changed")
            return source|{"reference":"Exact catalog metadata, not an independent verification"}
        if name=="ontology_read_sql_source":
            ident=args.get("asset_id")
            asset=observed_assets.get(ident,{})
            if asset.get("kind")!="snippet" or asset.get("source_kind")!="sql":
                raise ValueError("Inspect a SQL-source snippet first")
            source=sql_source(asset["session_id"],state.result(asset["session_id"],asset["source_id"]))
            if source["source_digest"]!=asset["source_digest"] or asset["quote"] not in source["text"]:
                raise ValueError("SQL source changed")
            return {k:v for k,v in source.items() if k!="source_assets"}|{"reference":"Observed SQL, not a certified business definition"}
        if name=="ontology_read_evidence":
            request=LinkedEvidenceRead(**args)
            asset=observed_assets.get(request.asset_id,{})
            ref=next((e for e in asset.get("evidence_links",[]) if e["id"]==request.evidence_id),None)
            if ref is None:
                raise ValueError("Inspect a knowledge asset or classified document with this linked evidence first")
            if "document:"+ref["document_id"] not in catalog.nodes or catalog.nodes["document:"+ref["document_id"]].get("context_excluded"):
                raise ValueError("Document outside active context")
            ev=store.evidence(request.evidence_id)
            if not same_evidence(ev,ref):
                raise ValueError("Linked source evidence no longer matches")
            seen_evidence[ev["id"]]=ev
            return evidence_preview(ev)|{"reference":"Model-classified document source; not semantic verification" if asset.get("classification") else "Explicit knowledge source link; not semantic verification"}
        if name=="read_extracted_field_evidence":
            request=ExtractionEvidenceRead(**args)
            asset=observed_assets.get(request.asset_id,{})
            table=asset.get("provenance_table")
            if not table or table not in catalog.tables or asset.get("kind")!="dataset" or asset.get("context_excluded"):
                raise ValueError("Inspect a published extraction dataset first")
            sql=f"SELECT evidence_id,representation,source_quote,source_literal,validation_status,source_sha256 FROM {quoted(table)} WHERE document_id=? AND field_name=?"
            await emit("sql",{"sql":sql,"sql_params":[request.document_id,request.field_name]})
            r=await warehouse("POST","/execute",{"sql":sql,"allowed":[table],"params":[request.document_id,request.field_name],"expected_snapshot_id":catalog.snapshot_id})
            if r.get("error") or not r.get("rows") or r.get("snapshot_id")!=catalog.snapshot_id:
                raise ValueError("No matching field provenance in the active snapshot")
            ident,rep,quote,literal,validation,sha=r["rows"][0]
            ev=store.evidence(ident)
            if ev["document_id"]!=request.document_id or ev["sha256"]!=sha or "document:"+request.document_id not in catalog.nodes or catalog.nodes["document:"+request.document_id].get("context_excluded"):
                raise ValueError("Field provenance outside current document scope")
            seen_evidence[ident]=ev
            return evidence_preview(ev)|{"field":request.field_name,"representation":rep,"source_quote":quote,"source_literal":literal,"validation_status":validation}
        if name=="search_documents":
            request=DocumentSearch(**args)
            scope=[n["document_id"] for n in catalog.nodes.values() if n["kind"]=="document" and not n.get("context_excluded")]
            chosen=[request.document_id] if request.document_id is not None else request.document_ids
            if chosen is not None:
                if not set(chosen).issubset(scope):raise ValueError("Document outside current conversation or not ready")
                scope=chosen
            elif settings.document_ids is None:
                scope=[i for i in scope if i in active_document_ids]
            if len(scope)>500:raise ValueError("Choose a narrower document scope (maximum 500 ready documents)")
            out=await asyncio.to_thread(perform_search,Search(**(settings.model_dump(exclude={"allow_ingest","allow_vision_ingest","allow_ontology_write"})|{"document_ids":scope}),query=request.query,top_k=request.top_k))
            hits=[]
            for ev in out["results"]:
                retrieved[ev["id"]]=ev
                hits.append(evidence_preview(ev))
            payload=compact({"results":hits,"strategy":out["strategy"],"ranker":out["ranker"],"warning":out.get("warning")})
            for hit in payload.get("results",[]):seen_evidence[hit["id"]]=retrieved[hit["id"]]
            return payload
        if name=="inspect_document_evidence":
            request=EvidenceRead(**args)
            if request.evidence_id not in seen_evidence:raise ValueError("Select evidence returned by search_documents or ontology_read_evidence")
            ev=seen_evidence[request.evidence_id];field={"text":"raw_text","table":"table_markdown","vision":"summary","chart":"chart_data"}[request.representation]
            value=ev.get(field) or ""
            if request.representation=="chart" and value:value=dump(value)
            if not value:raise ValueError("Requested representation is unavailable; inspect the original image when appropriate")
            if request.offset>=len(value):raise ValueError("Offset is outside the selected representation")
            end=request.offset+5000
            return {"evidence_id":request.evidence_id,"filename":ev["filename"],"page_num":ev["page_num"],
                    "representation":request.representation,"content":value[request.offset:end],
                    "offset":request.offset,"next_offset":end if end<len(value) else None}
        if name=="inspect_visual_evidence":
            ident=args.get("evidence_id");kind=args.get("kind")
            if ident not in seen_evidence or kind not in ("page","crop") or len(image_calls)>=3:
                raise ValueError("Select retrieved evidence and a valid preview; three images per turn")
            ev=seen_evidence[ident];relative=ev.get(kind+"_image_path")
            if not relative:raise ValueError("Image is not available")
            from .media_ingest import vision_image
            part=await asyncio.to_thread(vision_image,asset_path(evidence_root,relative))
            inspected.add(ident);image_calls.append(ident)
            return VisualToolResult({"evidence_id":ident,"filename":ev["filename"],"page":ev["page_num"],"view":kind},part.inline_data.data,part.inline_data.mime_type)
        offset=0
        if name=="execute_sql":
            request = AgentSQLQuery(**args)
            sql = request.sql
            params, inputs = [], []
            if request.metric_inputs:
                sql, params, inputs = compose_metrics(sql, request.metric_inputs, catalog.metrics, list(catalog.tables))
                missing_metrics = [m["ontology_id"] for m in inputs if m["ontology_id"] not in observed_assets]
                if missing_metrics:
                    raise ValueError("Inspect metric definitions with ontology_get_asset first: " + ", ".join(dict.fromkeys(missing_metrics)))
            _, used = guard(sql, list(catalog.tables))
            excluded=[i for i in ["dataset:"+table for table in used]+[m["ontology_id"] for m in inputs] if catalog.nodes.get(i,{}).get("context_excluded")]
            if excluded: raise ValueError("Deprecated assets excluded from automatic analysis: "+", ".join(excluded))
            missing=[f"dataset:{table}" for table in used if f"dataset:{table}" not in observed_assets]
            if missing:raise ValueError("Inspect dataset assets with ontology_get_asset first: "+", ".join(missing))
            r = await run_sql(s, sql, params, catalog=catalog, metric_inputs=inputs)
        elif name=="execute_metric":
            request=MetricQuery(**args)
            if catalog.nodes.get("metric:"+request.metric_id,{}).get("context_excluded"):
                raise ValueError("Deprecated metric excluded from automatic analysis")
            r=await run_metric(s,request,catalog=catalog,on_sql=emit)
        elif name=="inspect_result":
            request=ResultRead(**args)
            r=state.result(s,request.result_id)
            offset=request.offset
        elif name=="finish_analysis":
            final=Finish(**args)
            answer=final.answer.strip();ids=list(dict.fromkeys(final.evidence_ids))
            ontology_ids=list(dict.fromkeys(final.ontology_ids));rid=final.result_id
            if not answer:raise ValueError("Missing valid answer")
            if set(ids).intersection(results):
                raise ValueError("Use result_id for a query result; evidence_ids accepts only document evidence")
            if not set(ids).issubset(seen_evidence):raise ValueError("Cite only evidence actually returned by tools")
            if any(catalog.nodes.get("document:"+seen_evidence[i]["document_id"],{}).get("context_excluded") for i in ids):
                raise ValueError("Do not cite evidence from excluded documents")
            if any(seen_evidence[i]["element_type"] in ("page_image","picture","figure","chart") and i not in inspected for i in ids):
                raise ValueError("Inspect original page or crop pixels before citing visual evidence")
            if not set(ontology_ids).issubset(observed_assets):raise ValueError("Inspect ontology asset before citing its definition")
            if any(catalog.nodes.get(i,{}).get("context_excluded") for i in ontology_ids):raise ValueError("Do not cite deprecated or unavailable ontology assets in automatic analysis")
            if rid and rid not in results:raise ValueError("Select an executed or inspected result")
            if final.chart_kind and not rid:raise ValueError("A chart requires an executed result")
            spec=chart(results[rid],ChartRequest(result_id=rid,kind=final.chart_kind,x=final.x,y=final.y)) if rid and final.chart_kind else None
            warning="Result belongs to an older snapshot." if rid and results[rid].get("snapshot_id")!=catalog.snapshot_id else None
            job_reports=[old|job_status(ident) for ident,old in jobs.items()]
            return {"answer":answer,"completion":final.completion,"evidence_ids":ids,"ontology_ids":ontology_ids,
                    "processing_jobs":job_reports,
                    "ontology_citations":[observed_assets[i] for i in ontology_ids],"result_id":rid,"chart":spec,
                    "retrieved_ids":list(retrieved),"seen_evidence_ids":list(seen_evidence),"warning":warning,
                    "grounding_status":"executed_result" if rid else "cited_sources" if ids else "ontology_context" if ontology_ids else "processing_job" if job_reports else "unverified","trace":trace,
                    **({"partial_result_ids":[ident for ident in executed_ids[-5:] if ident != rid]}
                       if final.completion == "partial" else {})}
        else:raise ValueError("Unsupported tool")
        if name in {"execute_sql", "execute_metric"}:
            executed_ids.append(r["id"])
            state.checkpoint(turn, {"partial_result_ids": executed_ids[-5:]})
        await emit("result",{"result_id":r["id"],"row_count":r["row_count"],
            "sql":r.get("sql"),"sql_params":r.get("sql_params",[]),"truncated":r.get("truncated",False),
            "metric":(r.get("metric") or {}).get("definition",{}).get("name")})
        return preview(r,offset)

    def incomplete(kind, message, provider_status=None):
        status = "partial" if executed_ids else "failed"
        data = {"error":message,"error_kind":kind,"trace":trace,"processing_jobs":list(jobs.values()),
                "partial_result_ids":executed_ids[-5:]}
        if provider_status is not None:
            data["provider_status"] = provider_status
        state.finish(turn, status, data)
        return {"turn_id":turn,"status":status,**data}

    async def work():
        try:
            # Provide real context hints even when a metric/dataset ID is already
            # known. Hints are not citations; the agent must inspect selected assets.
            if any(n["kind"] in ("page","snippet","knowledge") for n in catalog.nodes.values()):
                try:
                    context=await retrieve_context(catalog,memory,q.question[:500],None,20,0,context_profile.agent_ranker,context_profile)
                    hints=[{"id":r["id"],"kind":r["kind"]} for r in context["results"] if r["kind"] in ("page","snippet","knowledge")][:6]
                    used={h["id"] for h in hints}
                    recorded=context|{"results":[r for r in context["results"] if r["id"] in used]}
                    if hints:
                        search_id=memory.record_search(context_actor,q.question[:500],recorded,catalog)
                        context_searches[search_id]=used
                        profile["context_candidates"]=hints
                    await emit("context_retrieval",{"ranker":context["ranker"],"candidate_count":len(hints),
                                                    **({"warning":context["warning"]} if context.get("warning") else {})})
                except ValueError as exc:
                    await emit("context_retrieval",{"ranker":"unavailable","candidate_count":0,"warning":str(exc)[:250]})
            data=await asyncio.wait_for(run_agent(profile,history,q.question,dispatch,emit,artifacts=state.results(s)[:6]),timeout=180)
            status = "partial" if data.get("completion") == "partial" else "done"
            state.finish(turn,status,data)
            for search_id, ids in context_searches.items():
                for ident in ids.intersection(data.get("ontology_ids",[])):
                    try: memory.submit_feedback(search_id,ident,"cited",actor=context_actor)
                    except Exception:
                        import logging
                        logging.getLogger(__name__).exception("Context citation telemetry failed")
            await events.put(("final",{"turn_id":turn,"status":status,**data}))
        except asyncio.CancelledError:
            incomplete("cancelled", "The analysis was stopped.")
            raise
        except AgentFailure as exc:
            await events.put(("error", incomplete(exc.kind, str(exc), exc.provider_status)))
        except TimeoutError:
            await events.put(("error", incomplete("timeout", "The analysis took too long to complete.")))
        except Exception:
            await events.put(("error", incomplete("internal_error", "The workspace could not complete this analysis.")))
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
            # The task can be cancelled before work() enters its try block.
            state.interrupt(turn)
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"},
        background=BackgroundTask(state.interrupt,turn))

dist=Path(os.getenv("VHIN_FRONTEND","frontend/dist"))
if dist.is_dir():app.mount("/",StaticFiles(directory=dist,html=True),name="workspace")
