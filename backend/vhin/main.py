"""Vhin's single-owner, loopback-only API; no home-grown session or model engine."""
import asyncio,json,httpx
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse,StreamingResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .config import ROOT
from pydantic import BaseModel,Field
from unitycatalog.knowledge.errors import KnowledgeApiError
from omnigent_client import OmnigentError,OmnigentClient
from .config import Config
from .profiles import ProfileInput,ensure_default,save,runtime_name,install
from .store import read,records,new_id,write
from .ontology import tables,tool,client
from .knowledge import search as knowledge_search
from .query import execute
from .ingest import receive,register
from .sessions import upstream,owned,snapshot,summary,public_event
from .documents import extract,sync
from .charts import ChartRequest,create_artifact

async def model_ready(cfg):
    if not cfg.inference or cfg.provider!="vhin-local" or not cfg.model_url:return False
    try:
        async with httpx.AsyncClient(timeout=3,trust_env=False) as http:
            response=await http.get(cfg.model_url.removesuffix("/v1")+"/health")
            return response.is_success and response.json().get("status")=="ok"
    except (ValueError,httpx.HTTPError):
        return False

def create_app(cfg=None):
    cfg=cfg or Config.load()
    @asynccontextmanager
    async def lifespan(app):
        cfg.ensure()
        yield
    app=FastAPI(title="Vhin",lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1"])
    # No cross-origin mutation. The dev UI proxies /api; production is same-origin.
    @app.middleware("http")
    async def origin_guard(request: Request,call_next):
        if request.method not in {"GET","HEAD","OPTIONS"}:
            origin=request.headers.get("origin")
            if origin and origin not in {"http://localhost:5173","http://127.0.0.1:5173","http://localhost:8000","http://127.0.0.1:8000"}:
                return JSONResponse({"detail":"Cross-origin writes denied"},status_code=403)
        return await call_next(request)
    @app.exception_handler(KeyError)
    async def key_error(request,e): return JSONResponse({"detail":"Not found"},status_code=404)
    @app.exception_handler(ValueError)
    async def value_error(request,e): return JSONResponse({"detail":str(e)[:1000]},status_code=400)
    @app.exception_handler(KnowledgeApiError)
    async def knowledge_error(request,e): return JSONResponse({"detail":"Unity Catalog refused the operation"},status_code=e.status if e.status in (400,403,404,409) else 502)
    @app.exception_handler(OmnigentError)
    async def omni_error(request,e): return JSONResponse({"detail":"Omnigent request failed; check isolated upstream logs"},status_code=502)
    @app.get("/api/health")
    async def health():
        omni=False; unity=False; host_ready=False
        try:
            async with upstream(cfg) as c:
                await c.info();omni=True
                if cfg.inference:host_ready=sum(bool(h.launchable) for h in await c.sessions.list_launch_hosts(harness=cfg.harness))==1
        except Exception: pass
        try: await asyncio.to_thread(tables,cfg);unity=True
        except Exception: pass
        ready=await model_ready(cfg)
        return {"omni":omni,"unity":unity,"inference_enabled":cfg.inference and host_ready and ready,"host_ready":host_ready,"model_ready":ready,"harness":cfg.harness,
                "model":cfg.model,"admin_configured":bool(cfg.admin_token_file and cfg.admin_token_file.is_file())}
    @app.get("/api/agents")
    async def agents():
        rows=records(cfg.state/"agents")
        active=set()
        try:
            async with upstream(cfg) as c: active={a.name for a in await c.sessions.list_registered_agents() if a.harness==cfg.harness}
        except Exception: pass
        return [{**v,"active":runtime_name(v["id"]) in active} for v in rows]
    @app.post("/api/agents",status_code=201)
    async def add_agent(body:ProfileInput):
        available={t["id"] for t in await asyncio.to_thread(tables,cfg)}
        if not set(body.datasets)<=available: raise HTTPException(403,"Dataset is not authorized")
        names={d["name"] for d in await asyncio.to_thread(lambda:list(client(cfg).list_domains()))}
        if not set(body.domains)<=names:raise HTTPException(400,"Select existing Unity domains")
        data=save(cfg,body)
        try:
            await install(cfg,data)
        except (ValueError,httpx.HTTPError):
            return {**data,"active":False,"notice":"Saved; registration unavailable. Try Activate after the runtime is reachable."}
        return {**data,"active":True,"notice":"Profile registered."}
    @app.post("/api/agents/{pid}/activate")
    async def activate_agent(pid:str):
        profile=read(cfg.state/"agents",pid)
        # Never accept commands or a bundle from the browser; recheck present scope.
        available={t["id"] for t in await asyncio.to_thread(tables,cfg)}
        domains={d["name"] for d in await asyncio.to_thread(lambda:list(client(cfg).list_domains()))}
        if not set(profile["datasets"])<=available or not set(profile["domains"])<=domains:
            raise HTTPException(409,"Profile scope is no longer available")
        async with upstream(cfg) as c:
            existing=next((a for a in await c.sessions.list_registered_agents() if a.name==runtime_name(pid) and a.harness==cfg.harness),None)
        if not existing:await install(cfg,profile)
        return {**profile,"active":True}
    @app.get("/api/datasets")
    def datasets(): return tables(cfg)
    @app.post("/api/datasets/upload",status_code=201)
    async def upload_dataset(file:UploadFile):
        if not cfg.admin_token_file or not cfg.admin_token_file.is_file(): raise HTTPException(409,"Operator Unity admin token is required to register a dataset")
        label=(file.filename or "dataset")[:120]
        kind=label.rsplit(".",1)[-1].lower()
        if kind not in {"csv","parquet"}: raise ValueError("Only CSV and Parquet are supported")
        ident=new_id();folder=cfg.state/"uploads"/ident;folder.mkdir()
        path=folder/("input."+kind)
        try:
            await receive(file,path)
            return await asyncio.to_thread(register,cfg,ident,folder,kind,label)
        finally:path.unlink(missing_ok=True)
    @app.get("/api/knowledge/domains")
    async def domains(): return {"domains":await asyncio.to_thread(lambda:list(client(cfg).list_domains()))}
    @app.get("/api/knowledge/search")
    async def search(q:str,profile_id:str|None=None):
        profile=read(cfg.state/"agents",profile_id) if profile_id else None
        return await knowledge_search(cfg,q,profile)
    class CreateSession(BaseModel):
        profile_id:str
        title:str=Field(default="New analysis",max_length=120)
    @app.get("/api/sessions")
    async def sessions():
        async with upstream(cfg) as c:
            rows=await c.sessions.list(limit=100)
            known={r["id"] for r in records(cfg.state/"agents")}
            ids={a.id:a.name for a in await c.sessions.list_registered_agents()}
            out=[]
            for row in rows:
                pid=row.labels.get("vhin_profile")
                if pid not in known:continue
                if ids.get(row.agent_id)==runtime_name(pid):out.append(summary(row))
                else:
                    # List summaries have agent_id, not agent_name; use actual detail for older registrations.
                    try:out.append(summary(await owned(cfg,c,row.id)))
                    except KeyError:continue
            return out
    @app.post("/api/sessions",status_code=201)
    async def new_session(body:CreateSession):
        read(cfg.state/"agents",body.profile_id)
        async with upstream(cfg) as c:
            agent=next((a for a in await c.sessions.list_registered_agents() if a.name==runtime_name(body.profile_id) and a.harness==cfg.harness),None)
            if not agent: raise HTTPException(409,"Profile is not registered; activate it in Agents")
            args={"title":body.title,"labels":{"vhin_profile":body.profile_id}}
            if cfg.inference:
                hosts=[h for h in await c.sessions.list_launch_hosts(harness=cfg.harness) if h.launchable]
                if len(hosts)!=1:raise HTTPException(409,"Expected exactly one isolated launchable Omnigent host")
                workspace=cfg.state/"runtime-workspace";workspace.mkdir(exist_ok=True)
                args.update(host_id=hosts[0].host_id,workspace=str(workspace))
                async with asyncio.timeout(90):
                    async with OmnigentClient(base_url=cfg.omni_url,timeout=85) as launcher:
                        s=await launcher.sessions.create_from_agent_id(agent.id,**args)
                if s.host_id!=hosts[0].host_id or not s.runner_id:raise HTTPException(502,"Omnigent did not bind the session to its host")
            else:s=await c.sessions.create_from_agent_id(agent.id,**args)
            return summary(s)
    @app.get("/api/sessions/{sid}")
    async def get_session(sid:str):
        async with upstream(cfg) as c:return await snapshot(cfg,c,sid)
    class Turn(BaseModel): text:str=Field(min_length=1,max_length=12000)
    @app.post("/api/sessions/{sid}/turn")
    async def send_turn(sid:str,body:Turn):
        if not cfg.inference: raise HTTPException(409,"Inference is disabled until owner verifies model and harness restrictions")
        if not await model_ready(cfg):raise HTTPException(503,"Local model is unavailable")
        async with upstream(cfg) as c:
            s=await owned(cfg,c,sid)
            if s.status!="idle": raise HTTPException(409,"Session is not idle")
            if s.harness!=cfg.harness or not s.host_id or not s.runner_id:
                raise HTTPException(409,"Session is not bound to the configured harness; create a new session")
            hosts=[h for h in await c.sessions.list_launch_hosts(harness=cfg.harness) if h.launchable]
            if len(hosts)!=1 or hosts[0].host_id!=s.host_id:
                raise HTTPException(409,"Session owner host is not the sole launchable local host")
            return await c.sessions.post_event(sid,{"type":"message","data":{"role":"user","content":[{"type":"input_text","text":body.text}]}})
    @app.post("/api/sessions/{sid}/cancel")
    async def cancel(sid:str):
        async with upstream(cfg) as c:
            await owned(cfg,c,sid);await c.sessions.interrupt(sid)
        return {"requested":True}
    @app.get("/api/sessions/{sid}/events")
    async def events(sid:str,request:Request):
        async with upstream(cfg) as c: session=await owned(cfg,c,sid)
        profile_id=session.labels.get("vhin_profile")
        async def stream():
            try:
                async with upstream(cfg) as c:
                    # Reconcile durable snapshot after connecting; live SSE has no replay.
                    opened=asyncio.Event()
                    async def consume(queue):
                        async for e in c.sessions.stream(sid,opened=opened):
                            v=public_event(e,cfg,profile_id)
                            if v: await queue.put(v)
                    q=asyncio.Queue(maxsize=128);task=asyncio.create_task(consume(q))
                    try:
                        await asyncio.wait_for(opened.wait(),10)
                        yield "data: "+json.dumps({"type":"snapshot","session":await snapshot(cfg,c,sid)})+"\n\n"
                        while not await request.is_disconnected():
                            try: v=await asyncio.wait_for(q.get(),15)
                            except asyncio.TimeoutError:
                                if task.done(): break
                                yield ": heartbeat\n\n";continue
                            if v["type"]=="refresh":v={"type":"snapshot","session":await snapshot(cfg,c,sid)}
                            yield "data: "+json.dumps(v)+"\n\n"
                    finally:
                        task.cancel();await asyncio.gather(task,return_exceptions=True)
            except Exception:
                yield 'data: {"type":"disconnected"}\n\n'
        return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
    class Query(BaseModel):
        profile_id:str
        sql:str=Field(min_length=1,max_length=12000)
    @app.post("/api/query")
    def query(body:Query):return execute(cfg,read(cfg.state/"agents",body.profile_id),body.sql)
    @app.get("/api/results")
    def list_results(profile_id:str):
        read(cfg.state/"agents",profile_id)
        return [{k:v[k] for k in ("id","sql","row_count","elapsed_ms","created_at")} for v in sorted(records(cfg.state/"results"),key=lambda v:v["created_at"]) if v["profile_id"]==profile_id]
    @app.post("/api/charts")
    def make_chart(body:ChartRequest):
        result=read(cfg.state/"results",body.result_id)
        return create_artifact(cfg,result["profile_id"],body)
    @app.get("/api/charts/{cid}")
    def get_chart(cid:str):return read(cfg.state/"charts",cid)
    @app.get("/api/documents")
    def documents(): return [{k:v for k,v in r.items() if k!="pages"} for r in records(cfg.state/"documents")]
    @app.get("/api/documents/{ident}")
    def get_document(ident:str): return read(cfg.state/"documents",ident)
    @app.get("/api/documents/{ident}/file")
    def document_file(ident:str):
        r=read(cfg.state/"documents",ident)
        return FileResponse(cfg.state/"documents"/ident/"original.pdf",media_type="application/pdf",headers={"Content-Disposition":"inline"})
    @app.post("/api/documents/upload",status_code=201)
    async def upload_pdf(file:UploadFile):
        filename=(file.filename or "document.pdf")[:120]
        if not filename.lower().endswith(".pdf"):raise ValueError("Only PDFs are supported")
        ident=new_id(); folder=cfg.state/"documents"/ident;folder.mkdir()
        path=folder/"original.pdf"
        try:
            await receive(file,path)
            with path.open("rb") as f:
                if f.read(5)!=b"%PDF-":raise ValueError("Invalid PDF header")
        except Exception:
            path.unlink(missing_ok=True); folder.rmdir();raise
        try:return await asyncio.to_thread(extract,cfg,ident,filename)
        except ValueError as e:
            write(cfg.state/"documents"/(ident+".json"),{"id":ident,"filename":filename,"status":"failed","error":str(e),"pages":[]})
            raise
    class ReviewPDF(BaseModel):
        dataset_id:str
        confirmed:bool=False
    @app.post("/api/documents/{ident}/sync")
    def sync_pdf(ident:str,body:ReviewPDF):
        if not body.confirmed:raise HTTPException(409,"Human review confirmation is required")
        return sync(cfg,ident,body.dataset_id)
    class Draft(BaseModel):
        domain:str=Field(min_length=1,max_length=100)
        title:str=Field(min_length=1,max_length=120)
        body:str=Field(min_length=1,max_length=12000)
    class Confirm(BaseModel): confirmed:bool=False
    @app.get("/api/knowledge/pages")
    def pages():return list(client(cfg,True).list_pages())
    @app.post("/api/knowledge/drafts",status_code=201)
    def create_draft(body:Draft):
        return client(cfg,True).create_page(body.domain,body.title,body=body.body,state="DRAFT")
    @app.post("/api/knowledge/pages/{ident}/publish")
    def publish(ident:str,body:Confirm):
        if not body.confirmed:raise HTTPException(409,"Human publication confirmation is required")
        admin=client(cfg,True); page=admin.get_page(ident)
        if page.get("state")!="DRAFT":raise HTTPException(409,"Only native DRAFT pages may be published")
        return admin.update_page(ident,{"state":"PUBLISHED"})
    @app.get("/api/results/{rid}")
    def result(rid:str): return read(cfg.state/"results",rid)
    dist=ROOT/"frontend/dist"
    if dist.is_dir():
        app.mount("/assets",StaticFiles(directory=dist/"assets"),name="assets")
        @app.get("/",include_in_schema=False)
        def index(): return FileResponse(dist/"index.html")
    return app

app=create_app()
