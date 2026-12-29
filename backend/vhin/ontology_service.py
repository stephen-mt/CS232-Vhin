"""Single-writer ontology owner, real MCP tools and internal lifecycle API."""
from contextlib import asynccontextmanager
import asyncio
from datetime import datetime, timezone, timedelta
import json
import os
import threading
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
from .context import ContextStore, KnowledgeDraft, Scope, Mode, EdgeKind, uid, now, dump, MODAL
from .provider import embed, model_config, embedding_model
from .metrics import definitions,validate_definition
from .learning import LearningSource, learn, existing, enqueue, process_one

store=ContextStore(Path(os.getenv("VHIN_ONTOLOGY_DB","/tmp/vhin-v2/ontology.db")))
warehouse=os.getenv("VHIN_WAREHOUSE_URL","http://duckdb-worker:8012")
mcp=FastMCP("Vhin Ontology",stateless_http=True,json_response=True,streamable_http_path="/",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=["ontology-mcp:*","127.0.0.1:*","localhost:*"],allowed_origins=[]))
index_lock=threading.Lock()
visual_lock=threading.Lock()
visual_state={"model":None,"status":"not_started","error":None}
visual_encoder=None
visual_root=Path(os.getenv("VHIN_EVIDENCE","/data/evidence"))

def reindex_visual():
    from .visual_retrieval import enabled,backfill_pages,pending,index_pages,encoder
    global visual_encoder
    if not enabled() or not visual_lock.acquire(False):
        return 0
    try:
        backfill_pages(store,visual_root)
        if not pending(store,limit=1):
            visual_state.update(status="empty",error=None)
            return 0
        visual_state.update(status="loading" if visual_encoder is None else "indexing",error=None)
        visual_encoder=encoder()
        visual_state["model"]=visual_encoder.identity
        n=index_pages(store,visual_root,visual_encoder,limit=2)
        visual_state.update(status="indexing" if pending(store,visual_encoder.identity,limit=1) else "ready",error=None)
        return n
    except Exception as exc:
        visual_state.update(status="failed",error=type(exc).__name__)
        print("Native visual indexing failed:",type(exc).__name__,flush=True)
        return 0
    finally:
        visual_lock.release()

def visual_health():
    from .visual_retrieval import enabled
    if not enabled():
        return {"enabled":False,"status":"disabled"}
    with store.connect() as db:
        count=db.execute("SELECT count(*) FROM visual_pages p JOIN snippet_sources s ON p.item_id=s.item_id WHERE s.active=1").fetchone()[0]
        indexed=db.execute("""SELECT count(*) FROM visual_embeddings v JOIN snippet_sources s ON v.item_id=s.item_id
             WHERE s.active=1 AND v.model=?""",(visual_state["model"],)).fetchone()[0]
    return {"enabled":True,**visual_state,"indexed_pages":indexed,"candidate_pages":count}


def manifest():
    with httpx.Client(timeout=10,trust_env=False) as c:
        r=c.get(warehouse+"/manifest");r.raise_for_status();return r.json()

def seed():
    if os.getenv("VHIN_BOOTSTRAP_DEMO","on")!="on" or store.domains(): return
    # Initial retail example only; knowledge, not question routing logic.
    with store.connect(True) as db:
        if db.execute("SELECT count(*) FROM domains").fetchone()[0]: return
        db.execute("INSERT INTO domains VALUES('retail','Retail analytics','Synthetic sales and business definitions')")
        vals=[
          ("retail-revenue-v1","net-revenue","Legacy net revenue policy","Net revenue previously included refunded transactions; superseded by policy v2.",["revenue","doanh thu"],"deprecated"),
          ("retail-revenue-v2","net-revenue","Net revenue — current policy","Net revenue is sum of net_amount for completed sales only. Refunded and cancelled orders are excluded. Amounts are VND. Filter by order_date, group by region, channel or category. Certified metric: net_revenue.",["doanh thu thuần","net sales","revenue","turnover"],"certified"),
          ("retail-orders","orders","Completed orders","Count distinct order_id where status is completed; do not count line items as separate orders. Certified metric: order_count.",["đơn hàng","order volume"],"certified"),
          ("retail-margin","margin","Gross margin","Gross margin in VND is SUM(net_amount - cost) for completed sales. It is an absolute amount, not a percentage. Certified metric: gross_margin.",["lợi nhuận gộp","profit"],"certified"),
          ("retail-sales-grain","sales-grain","Sales grain and dimensions","One row per order in sales. order_date is calendar date; region: South, Central, North; channel: Online, Store; category: Home, Electronics, Fashion. status distinguishes completed, refunded, cancelled.",["schema","grain","khu vực","kênh bán"],"certified"),
        ]
        for ident,key,title,body,syn,status in vals:
            store._create(db,KnowledgeDraft(domain_id="retail",concept_key=key,title=title,body=body,synonyms=syn,assets=["sales"],source_ref="demo business policy",source_version="2" if ident.endswith("v2") else "1",supersedes_id="retail-revenue-v1" if ident.endswith("v2") else None),ident)
            db.execute("UPDATE items SET status=?,reviewed_at=? WHERE id=?",(status,now(),ident))
        for a,b,k in [("retail-revenue-v2","retail-revenue-v1","supersedes"),("retail-margin","retail-revenue-v2","computed_from"),("retail-orders","retail-sales-grain","defined_by"),("retail-revenue-v2","retail-sales-grain","defined_by")]:
            db.execute("INSERT INTO edges VALUES(?,?,?,?,'certified')",(uid(),a,b,k))

def check_assets(assets):
    if assets and not set(assets).issubset(manifest()["tables"]): raise ValueError("An asset is not registered in the current snapshot")

def reindex(limit=20):
    if not model_config()["embedding"]: return {"indexed":0,"available":False}
    if not index_lock.acquire(False): return {"indexed":0,"busy":True}
    model=embedding_model();count=0
    try:
        for variant in ("text","media"):
            for ident,text,digest in store.embedding_texts(variant,model,limit):
                if store.save_embedding(ident,variant,model,digest,embed(text)): count+=1
        return {"indexed":count,"available":True}
    finally: index_lock.release()

@mcp.tool()
def ontology_search(query:str,scope:Scope,mode:Mode="multimodal_ontorank",top_k:int=6,include_drafts:bool=False,include_deprecated:bool=False,as_of:str|None=None)->dict:
    """Search scoped knowledge with transparent relevance and authority; draft and historical items require opt-in."""
    vector=None; model=embedding_model();warning=None
    if mode!="keyword_strict" and model_config()["embedding"]:
        try: vector=embed(query,query=True)
        except Exception: warning="Embedding provider unavailable; lexical fallback."
    visual_query=None; native_model=None
    from .visual_retrieval import enabled
    if enabled() and mode in MODAL and visual_encoder is not None:
        # Do not load/send a native query when the profile has no indexed pages.
        with store.connect() as db:
            eligible=any(store.visible(store._item(r),scope,include_drafts,include_deprecated,as_of)
                for r in db.execute("""SELECT k.* FROM knowledge_items k JOIN visual_embeddings v ON k.id=v.item_id
                    WHERE v.model=? AND k.effective_status='learned'""",(visual_encoder.identity,)))
        if eligible:
            try:
                visual_query=visual_encoder.query(query);native_model=visual_encoder.identity
            except Exception:
                warning=(warning+" " if warning else "")+"Native visual retrieval unavailable."
    result=store.search(query,scope,mode,top_k,vector,model,include_drafts,include_deprecated,as_of,
        visual_query=visual_query,visual_model=native_model)
    if enabled(): result["native_visual_status"]=visual_health()["status"]
    if warning: result["warning"]=warning
    result["search_id"]=store.record_search(query,scope,result)
    return result|{"embedding_model":model}

def metric_definition(metric, scope):
    # The original Page is a stable reference to concept identity, not the
    # execution version. Only current, scoped, contract-compatible Pages run.
    if metric["base_table"] not in scope.datasets or metric["status"]!="certified":
        raise ValueError("Metric outside scope")
    anchor=store.get(metric["ontology_page_id"])
    if anchor["domain_id"] not in scope.domains or not set(anchor["assets"]).issubset(scope.datasets):
        raise KeyError("Metric outside scope")
    peers=[i for i in store.list_items("certified")
           if i["domain_id"]==anchor["domain_id"] and i["concept_key"]==anchor["concept_key"]
           and i["kind"]=="page" and store.visible(i,scope)]
    if len(peers)!=1:
        raise ValueError("Metric has conflicting certified definitions" if peers else "No active certified Page for metric concept")
    item=store.get(peers[0]["id"],scope,False,False)
    if metric["base_table"] not in item["assets"]:
        raise ValueError("Current Page no longer links the metric dataset")
    validate_definition(metric,item)
    return item

@mcp.tool()
def ontology_get_asset_info(asset_name_or_id:str,scope:Scope,include_drafts:bool=False,include_deprecated:bool=False)->dict:
    """Get a scoped ontology item, its relations/evidence, or an approved dataset schema, value profiles and certified metrics."""
    if asset_name_or_id.startswith("metric:"):
        metric=definitions().get(asset_name_or_id[7:])
        if not metric:raise KeyError(asset_name_or_id)
        return metric_definition(metric,scope)
    if asset_name_or_id in scope.datasets:
        m=manifest();table=m["tables"].get(asset_name_or_id)
        if not table: raise KeyError(asset_name_or_id)
        items=[i for i in store.list_items("certified") if asset_name_or_id in i["assets"] and store.visible(i,scope)]
        metrics=[];blocked=[]
        for d in definitions().values():
            if d["base_table"]!=asset_name_or_id or d["status"]!="certified":continue
            try:
                item=metric_definition(d,scope)
            except KeyError:continue # anchor outside scope
            except ValueError as exc:
                blocked.append({"id":d["id"],"name":d["name"],"reason":str(exc)})
                continue
            metrics.append(d|{"active_page_id":item["id"]})
        return {"table":table,"snapshot_id":m["snapshot_id"],"last_updated_at":m["last_updated_at"],"knowledge":[{"id":i["id"],"title":i["title"]} for i in items],"metrics":metrics,"blocked_metrics":blocked}
    return store.get(asset_name_or_id,scope,include_drafts,include_deprecated)

@mcp.tool()
def ontology_list_domains(scope:Scope)->list[dict]:
    """List domains accessible in the supplied trusted agent scope."""
    return [d for d in store.domains() if d["id"] in scope.domains]

@mcp.tool()
def ontology_create_page(draft:KnowledgeDraft,scope:Scope)->dict:
    """Propose knowledge for human review; never certifies it."""
    if draft.domain_id not in scope.domains or not set(draft.assets).issubset(scope.datasets): raise ValueError("Draft outside scope")
    check_assets(draft.assets)
    return store.create(draft)

@mcp.tool()
def ontology_submit_feedback(session_id:str,turn_id:str,verdict:str,used_ids:list[str],correction:str="",scope:Scope=Scope(),search_ids:list[str]|None=None)->dict:
    """Record one feedback verdict per turn, without automatically publishing knowledge."""
    if verdict=="used":return store.record_usage(session_id,turn_id,scope,search_ids or [],used_ids)
    # A cited definition may have been superseded while a user read the answer.
    # Keep feedback, but never boost a retired or now-inaccessible definition.
    valid=[]
    for ident in used_ids:
        try: store.get(ident,scope,False,False);valid.append(ident)
        except KeyError:continue
    store.feedback(session_id,turn_id,verdict,valid,correction)
    return {"saved":True}

@asynccontextmanager
async def lifespan(app):
    seed()
    if os.getenv("VHIN_BOOTSTRAP_DEMO","on")=="on":
        from .demo import install
        install(store,await asyncio.to_thread(manifest))
    # A process killed mid-job cannot leave work stuck forever.
    with store.connect(True) as db:
        db.execute("UPDATE documents SET status='queued',updated_at=? WHERE id IN (SELECT document_id FROM jobs WHERE status='running')",(now(),))
        db.execute("UPDATE jobs SET status='queued',stage='recovered',updated_at=? WHERE status='running'",(now(),))
        # Interrupted model requests are not retried automatically (charged quota unknown).
        db.execute("UPDATE learning_events SET state='failed',error='Worker interrupted',updated_at=? WHERE state='running'",(now(),))
    async def index_loop():
        while True:
            if model_config()["embedding"] and os.getenv("VHIN_AUTO_INDEX","off")=="on":
                try: await asyncio.to_thread(reindex,5)
                except Exception: pass # Health and explicit reindex expose provider state.
            await asyncio.sleep(90)
    async def visual_loop():
        from .visual_retrieval import enabled
        while enabled():
            n=await asyncio.to_thread(reindex_visual)
            await asyncio.sleep(2 if n else 60)
    async def learning_loop():
        while True:
            try:
                snapshot=(await asyncio.to_thread(manifest))["snapshot_id"]
                if model_config()["chat"] and os.getenv("VHIN_AUTO_LEARN","off")=="on":
                    await asyncio.to_thread(process_one,store,snapshot,max(0,min(50,int(os.getenv("VHIN_LEARN_DAILY_LIMIT","8")))))
                else:
                    with store.connect(True) as db:
                        db.execute("UPDATE snippet_sources SET active=0 WHERE snapshot<>'' AND snapshot<>?",(snapshot,))
            except Exception:
                pass # Queued status is visible; service/manifest may not yet be ready.
            await asyncio.sleep(12)
    tasks=[asyncio.create_task(index_loop()),asyncio.create_task(learning_loop()),asyncio.create_task(visual_loop())]
    try:
        async with mcp.session_manager.run(): yield
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

app=FastAPI(title="Vhin ontology",lifespan=lifespan)
app.mount("/mcp",mcp.streamable_http_app())
@app.exception_handler(ValueError)
async def invalid(req,exc): return JSONResponse({"detail":str(exc)},status_code=400)
@app.exception_handler(KeyError)
async def missing(req,exc): return JSONResponse({"detail":"Unknown or inaccessible object"},status_code=404)

@app.get("/health")
def health(): return {"ready":True,"embedding_configured":model_config()["embedding"],"native_visual":visual_health()}
@app.get("/internal/domains")
def domains(): return store.domains()
class Domain(BaseModel):
    id:str;name:str;description:str="";parent_id:str|None=None
@app.post("/internal/domains")
def domain(d:Domain):
    store.domain(d.id,d.name,d.description,d.parent_id);return {"saved":True}
@app.get("/internal/items")
def items(status:str|None=None): return store.list_items(status)
@app.get("/internal/items/{ident}")
def item(ident:str): return store.get(ident)
@app.post("/internal/items")
def create(d:KnowledgeDraft):
    check_assets(d.assets);return store.create(d)
class Review(BaseModel):
    action:str;title:str|None=None;body:str|None=None
    assets:list[str]|None=None;synonyms:list[str]|None=None
@app.post("/internal/items/{ident}/promote")
def promote(ident:str,q:dict):
    return store.promote(ident,q.get("concept_key"),q.get("supersedes_id"))
@app.post("/internal/items/{ident}/review")
def review(ident:str,q:Review):
    check_assets(q.assets);return store.review(ident,**q.model_dump())
class Relation(BaseModel):
    source:str;target:str;kind:EdgeKind;certify:bool=False
@app.post("/internal/edges")
def edge(q:Relation):
    store.edge(q.source,q.target,q.kind,q.certify);return {"saved":True}
@app.post("/internal/learn")
def learn_source(q:LearningSource):
    if q.automatic:raise ValueError("Use the automatic learning queue")
    check_assets(q.assets)
    if q.domain_id not in {d["id"] for d in store.domains()}:raise ValueError("Unknown domain")
    prior=existing(store,q)
    if prior is not None:return prior
    if not model_config()["chat"]:raise HTTPException(503,"Configure a chat model to extract knowledge")
    try:return learn(store,q)
    except ValueError:raise
    except Exception as exc:raise HTTPException(502,"Knowledge extraction failed. Check model, quota and structured-output support.") from exc

@app.post("/internal/observe")
def observe(q:LearningSource):
    if os.getenv("VHIN_AUTO_LEARN","off")!="on":return {"queued":False,"reason":"disabled"}
    check_assets(q.assets)
    if not q.assets or q.domain_id not in {d["id"] for d in store.domains()}:raise ValueError("Unknown source scope")
    return enqueue(store,q)

@app.post("/internal/usage")
def usage(q:dict):
    return store.record_usage(q["session_id"],q["turn_id"],Scope(**q["scope"]),q.get("search_ids",[]),q.get("used_ids",[]))
@app.get("/internal/overview")
def overview(): return store.usage_overview()
@app.get("/internal/learning-events")
def learning_events():
    with store.connect() as db:
        rows=[dict(r) for r in db.execute("SELECT fingerprint,state,attempts,created_at,updated_at,error,proposal_count,payload FROM learning_events ORDER BY created_at DESC LIMIT 100")]
    for r in rows:
        source=LearningSource.model_validate_json(r.pop("payload"))
        r.update(domain_id=source.domain_id,source_ref=source.source_ref,assets=source.assets,snapshot=source.snapshot)
    return {"enabled":os.getenv("VHIN_AUTO_LEARN","off")=="on","daily_limit":int(os.getenv("VHIN_LEARN_DAILY_LIMIT","8")),"events":rows}

@app.get("/internal/graph")
def graph():
    with store.connect() as db:
        items=store.list_items()
        nodes=[{"id":i["id"],"title":i["title"],"status":i["status"],"domain_id":i["domain_id"],"assets":i["assets"],"node_type":"knowledge"} for i in items]
        edges=[dict(r) for r in db.execute("SELECT * FROM edges ORDER BY id")]
    try: tables=manifest()["tables"]
    except Exception: tables={}
    for name in tables:
        nodes.append({"id":"dataset:"+name,"title":name,"status":"registered","node_type":"dataset"})
    for i in items:
        for name in i["assets"]:
            if name in tables:
                edges.append({"id":"asset:"+i["id"]+":"+name,"source_id":i["id"],"target_id":"dataset:"+name,"kind":"linked_asset","status":i["status"]})
    return {"nodes":nodes,"edges":edges}
@app.post("/internal/reindex")
def index():
    try: return reindex()
    except Exception: raise HTTPException(502,"Embedding provider failed. Check model, key and quota.")
@app.post("/internal/search")
def search(q:dict): return ontology_search(q["query"],Scope(**q["scope"]),q.get("mode","multimodal_ontorank"),q.get("top_k",6),q.get("include_drafts",False),q.get("include_deprecated",False),q.get("as_of"))
@app.get("/internal/documents")
def documents():
    with store.connect() as db:
        return [dict(r)|{"processing":json.loads(r["summary"]) if r["summary"] else None} for r in db.execute("SELECT d.*,j.id job_id,j.stage,j.progress,j.status job_status,p.summary FROM documents d JOIN jobs j ON d.id=j.document_id LEFT JOIN document_processing p ON p.document_id=d.id ORDER BY d.created_at DESC")]
class Document(BaseModel):
    id:str; filename:str;sha256:str;mime:str;domain_id:str
@app.post("/internal/documents")
def register(d:Document):
    with store.connect(True) as db:
        old=db.execute("SELECT * FROM documents WHERE sha256=?",(d.sha256,)).fetchone()
        if old:
            if old["domain_id"]!=d.domain_id: raise ValueError("Duplicate document belongs to another domain")
            return {"id":old["id"],"duplicate":True}
        db.execute("INSERT INTO documents(id,filename,sha256,mime,domain_id,status,created_at,updated_at) VALUES(?,?,?,?,?,'queued',?,?)",(d.id,d.filename,d.sha256,d.mime,d.domain_id,now(),now()))
        db.execute("INSERT INTO jobs VALUES(?,?,'queued',0,'queued',NULL,?)",(uid(),d.id,now()))
    return {"id":d.id,"duplicate":False}
@app.post("/internal/jobs/claim")
def claim():
    with store.connect(True) as db:
        cutoff=(datetime.now(timezone.utc)-timedelta(minutes=15)).isoformat()
        db.execute("UPDATE jobs SET status='queued',stage='lease expired',updated_at=? WHERE status='running' AND updated_at<?",(now(),cutoff))
        r=db.execute("SELECT j.id job_id,d.* FROM jobs j JOIN documents d ON d.id=j.document_id WHERE j.status='queued' ORDER BY j.updated_at LIMIT 1").fetchone()
        if not r: return None
        db.execute("UPDATE jobs SET status='running',stage='extracting',progress=5,updated_at=? WHERE id=?",(now(),r["job_id"]))
        db.execute("UPDATE documents SET status='processing',updated_at=? WHERE id=?",(now(),r["id"]))
        return dict(r)
@app.post("/internal/jobs/{job}/progress")
def progress(job:str,q:dict):
    with store.connect(True) as db:
        db.execute("UPDATE jobs SET progress=?,stage=?,updated_at=? WHERE id=? AND status='running'",(max(0,min(99,int(q["progress"]))),str(q["stage"])[:100],now(),job))
    return {"saved":True}
@app.post("/internal/jobs/{job}/fail")
def fail(job:str,q:dict):
    with store.connect(True) as db:
        r=db.execute("SELECT document_id FROM jobs WHERE id=? AND status='running'",(job,)).fetchone()
        if not r: raise KeyError(job)
        error=str(q["error"])[:1000]
        db.execute("UPDATE jobs SET status='failed',stage='failed',error=?,updated_at=? WHERE id=?",(error,now(),job))
        db.execute("UPDATE documents SET status='failed',error=?,updated_at=? WHERE id=?",(error,now(),r[0]))
    return {"saved":True}
@app.post("/internal/jobs/{job}/complete")
def complete(job:str,q:dict):
    with store.connect(True) as db:
        d=db.execute("SELECT d.* FROM documents d JOIN jobs j ON j.document_id=d.id WHERE j.id=? AND j.status='running'",(job,)).fetchone()
        if not d: raise KeyError(job)
        pages=int(q["pages"]); entries=q["evidence"]
        if not 1<=pages<=60 or not 1<=len(entries)<=1500: raise ValueError("Invalid ingestion size")
        source_key="document:"+d["domain_id"]+":"+d["filename"]
        summary=q.get("processing") or {"quality":"unknown","elements":len(entries)}
        if summary.get("quality") not in {"complete","partial","unknown"}:raise ValueError("Invalid extraction quality")
        prior_complete=db.execute("""SELECT 1 FROM documents old JOIN document_processing p ON p.document_id=old.id
            WHERE old.domain_id=? AND old.filename=? AND old.status='ready' AND old.id<>? AND json_extract(p.summary,'$.quality')='complete' LIMIT 1""",(d["domain_id"],d["filename"],d["id"])).fetchone()
        hold_previous=summary["quality"]=="partial" and bool(prior_complete)
        summary["held_previous_version"]=hold_previous
        db.execute("INSERT INTO document_processing VALUES(?,?) ON CONFLICT(document_id) DO UPDATE SET summary=excluded.summary",(d["id"],dump(summary)))
        # A replacement becomes current only after successful extraction.
        # Out-of-order completions cannot retire a newer ready version.
        newer=db.execute("SELECT 1 FROM documents WHERE domain_id=? AND filename=? AND status='ready' AND id NOT IN (SELECT document_id FROM document_processing WHERE json_extract(summary,'$.held_previous_version')=1) AND (created_at>? OR (created_at=? AND id>?))",(d["domain_id"],d["filename"],d["created_at"],d["created_at"],d["id"])).fetchone()
        if not newer and not hold_previous:db.execute("UPDATE snippet_sources SET active=0 WHERE source_key=?",(source_key,))
        for e in entries:
            box=e["bbox"]
            if len(box)!=4 or not (0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1) or not 1<=e["page_num"]<=pages: raise ValueError("Invalid evidence geometry")
            db.execute("""INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (e["id"],d["id"],e["page_num"],e["element_type"],dump(box),e["page_width"],e["page_height"],e["page_image_path"],e.get("crop_image_path"),e["raw_text"],e.get("table_html"),e.get("table_markdown"),e.get("summary"),int(e.get("vision_enriched",False))))
            body=e["raw_text"][:16000].strip()
            if e["element_type"]=="page_image":
                expected=f"{d['id']}/pages/page_{e['page_num']}.png"
                if box!=[0,0,1,1] or e["page_image_path"]!=expected or e.get("crop_image_path") or body:
                    raise ValueError("Invalid original page evidence")
                anchor=store._learned(db,KnowledgeDraft(domain_id=d["domain_id"],
                    title=f"{d['filename'][:160]} · p.{e['page_num']} · original page",concept_key="evidence-"+e["id"],
                    body="Original page image. Inspect the pixels before drawing factual conclusions.",kind="snippet",
                    source_kind="extracted", source_ref=d["filename"],source_version=d["sha256"],evidence_ids=[e["id"]]),
                    source_key,d["sha256"],active=not bool(newer) and not hold_previous)
                db.execute("INSERT INTO visual_pages VALUES(?,?,?,?,?)",(anchor,d["id"],e["page_num"],expected,e["id"]))
                continue
            if body or e.get("table_markdown") or e.get("summary") or e.get("crop_image_path"):
                # Keep enriched evidence separate: raw/text retrieval must not index vision summaries.
                body=body or f'Extracted {e["element_type"]} on page {e["page_num"]}.'
                store._learned(db,KnowledgeDraft(domain_id=d["domain_id"],title=f'{d["filename"]} · p.{e["page_num"]} · {e["element_type"]}'[:200],concept_key="evidence-"+e["id"],body=body,kind="snippet",source_kind="extracted",source_ref=d["filename"],source_version=d["sha256"],evidence_ids=[e["id"]]),source_key,d["sha256"],active=not bool(newer) and not hold_previous)
        db.execute("UPDATE documents SET status='ready',pages=?,error=NULL,updated_at=? WHERE id=?",(pages,now(),d["id"]))
        db.execute("UPDATE jobs SET status='done',progress=100,stage='ready',updated_at=? WHERE id=?",(now(),job))
    return {"saved":True}
@app.get("/internal/evidence/{ident}")
def evidence(ident:str):
    with store.connect() as db:
        r=db.execute("SELECT e.*,d.filename FROM evidence e JOIN documents d ON d.id=e.document_id WHERE e.id=?",(ident,)).fetchone()
        if not r: raise KeyError(ident)
        return dict(r)|{"bbox":json.loads(r["bbox"])}
@app.get("/internal/documents/{ident}/evidence")
def document_evidence(ident:str):
    with store.connect() as db:
        return [dict(r)|{"bbox":json.loads(r["bbox"])} for r in db.execute("SELECT * FROM evidence WHERE document_id=? ORDER BY page_num",(ident,))]
@app.post("/internal/documents/{ident}/retry")
def retry(ident:str):
    with store.connect(True) as db:
        n=db.execute("UPDATE documents SET status='queued',error=NULL,updated_at=? WHERE id=? AND status='failed'",(now(),ident)).rowcount
        if not n: raise ValueError("Only failed documents can be retried")
        db.execute("UPDATE jobs SET status='queued',stage='queued',error=NULL,progress=0,updated_at=? WHERE document_id=?",(now(),ident))
    return {"saved":True}
