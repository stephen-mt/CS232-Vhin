import hashlib
import json
from pathlib import Path

import pytest
import pymupdf
from fastapi.testclient import TestClient
from google.genai import types

from vhin import api_v2, ingest_v2
from vhin.documents import DocumentStore
from vhin.workspace import Workspace
from vhin.volume import export_document, inspect_source, stage


def pdf_bytes(text="Revenue is 120 million.",rotation=0):
    with pymupdf.open() as doc:
        page=doc.new_page(width=500,height=300)
        page.insert_text((35,60),text,fontsize=15)
        page.set_rotation(rotation)
        return doc.tobytes()


@pytest.fixture
def workspace(tmp_path,monkeypatch):
    upload=tmp_path/"uploads";upload.mkdir()
    images=tmp_path/"evidence";images.mkdir()
    volume=tmp_path/"volume"
    store=DocumentStore(tmp_path/"documents.db")
    monkeypatch.setattr(api_v2,"store",store)
    monkeypatch.setattr(api_v2,"state",Workspace(tmp_path/"sessions.db"))
    monkeypatch.setattr(api_v2,"uploads",upload)
    monkeypatch.setattr(api_v2,"evidence_root",images)
    monkeypatch.setattr(api_v2,"VOLUME",volume)
    monkeypatch.setattr(ingest_v2,"UPLOADS",upload)
    monkeypatch.setattr(ingest_v2,"EVIDENCE",images)
    async def unavailable(*args,**kwargs):
        from fastapi import HTTPException
        raise HTTPException(503,"Warehouse unavailable")
    monkeypatch.setattr(api_v2,"warehouse",unavailable)
    return store,volume,upload,images


def test_real_pdf_text_and_export(workspace):
    store,volume,uploads,images=workspace
    data=pdf_bytes(rotation=90)
    with TestClient(api_v2.app) as c:
        r=c.post("/api/volume/files",files={"file":("digital.pdf",data)})
        assert r.status_code==200,r.text
        assert c.post("/api/volume/files",files={"file":("digital.pdf",data)}).status_code==400
        assert c.get("/api/documents").json()==[]
        listed=c.get("/api/volume/files").json()["results"][0]
        assert listed["versions"]==[]
        probe=c.post("/api/volume/inspect",json={"name":"digital.pdf"}).json()
        assert probe["sample_pages"][0]["text_characters"]>10
        image=c.get("/api/volume/preview",params={"name":"digital.pdf","sha256":probe["sha256"],"page":1})
        assert image.headers["content-type"]=="image/png" and image.content.startswith(b"\x89PNG")
        assert c.get("/api/volume/preview",params={"name":"digital.pdf","sha256":"a"*64}).status_code==400
        assert {m["value"] for m in probe["methods"]}=={"pdf_text","layout","ocr","vision","raster"}
        assert c.post("/api/volume/process",json={"name":"digital.pdf","sha256":"a"*64,"strategy":"pdf_text"}).status_code==400
        req={"name":"digital.pdf","sha256":probe["sha256"],"strategy":"pdf_text"}
        r=c.post("/api/volume/process",json=req).json()
        ident=r["id"]
        assert c.post("/api/volume/process",json=req).json()["duplicate"]
        assert (uploads/ident).read_bytes()==data
        assert c.post(f"/api/documents/{ident}/markdown").status_code==400
        out=ingest_v2.extract(store.claim())
        assert out["processing"]["parser"]=="PyMuPDF text blocks"
        assert out["processing"]["ocr_mode"]=="disabled"
        assert out["processing"]["quality"]=="complete"
        store.complete(ident,out)
        ev=next(e for e in store.document_evidence(ident) if e["element_type"]=="text")
        assert "Revenue" in ev["raw_text"] and all(0<=x<=1 for x in ev["bbox"])
        assert ev["table_markdown"] is None
        before=c.post("/api/search",json={"query":"revenue","document_ids":[ident]}).json()["results"]
        result=c.post(f"/api/documents/{ident}/markdown",json={})
        assert result.status_code==200,result.text
        md=volume/result.json()["path"]
        assert md.is_file()
        assert "Revenue is 120 million." in md.read_text()
        assert ev["id"] in md.read_text()
        assert (md.parent/"pages/page_1.png").is_file()
        assert c.get(f"/api/documents/{ident}/markdown").text==md.read_text()
        after=c.post("/api/search",json={"query":"revenue","document_ids":[ident]}).json()["results"]
        assert before==after
        assert c.post(f"/api/documents/{ident}/markdown").json()["path"]==result.json()["path"]
        assert c.get("/api/volume/files").json()["results"][0]["versions"][0]["id"]==ident



def test_bundle_repair_preserves_previous_files(workspace):
    store,volume,_,_=workspace
    stage(volume,"source.pdf",pdf_bytes())
    with TestClient(api_v2.app) as c:
        digest=c.post("/api/volume/inspect",json={"name":"source.pdf"}).json()["sha256"]
        ident=c.post("/api/volume/process",json={"name":"source.pdf","sha256":digest,"strategy":"pdf_text"}).json()["id"]
        store.complete(ident,ingest_v2.extract(store.claim()))
        report=c.post(f"/api/documents/{ident}/markdown").json()
        md=volume/report["path"]
        original=md.read_text()
        md.write_text(original+"\nUser edit")
        (md.parent/"pages/page_1.png").unlink()
        assert c.get("/api/documents").json()[0]["processing"]["markdown_export"]["status"]=="incomplete"
        assert c.get(f"/api/documents/{ident}/markdown").status_code==400
        repair=c.post(f"/api/documents/{ident}/markdown").json()
        assert repair["status"]=="ready"
        old=volume/repair["previous_bundle"]
        assert (old/"document.md").read_text().endswith("User edit")
        assert md.read_text()==original
        assert c.get(f"/api/documents/{ident}/markdown").status_code==200
        # Same-size content tampering is caught by explicit verification.
        md.write_text("X"+original[1:])
        assert c.get(f"/api/documents/{ident}/markdown").status_code==400
        assert c.post(f"/api/documents/{ident}/markdown").json()["status"]=="ready"
        assert md.read_text()==original
        # Do not follow an unexpected symlink to another bundle.
        folder=md.parent
        folder.rename(folder.with_name("renamed"))
        folder.symlink_to(folder.with_name("renamed"),target_is_directory=True)
        assert c.get("/api/documents").json()[0]["processing"]["markdown_export"]["status"]=="incomplete"
        assert c.get(f"/api/documents/{ident}/markdown").status_code==400
        assert c.post(f"/api/documents/{ident}/markdown").status_code==400


def test_volume_rejects_unsafe_or_changed_sources(workspace,tmp_path):
    store,volume,_,_=workspace
    data=pdf_bytes()
    stage(volume,"source.pdf",data)
    (volume/"inbox"/"alias.pdf").symlink_to(volume/"inbox"/"source.pdf")
    with TestClient(api_v2.app) as c:
        assert c.post("/api/volume/inspect",json={"name":"../source.pdf"}).status_code==400
        assert c.post("/api/volume/inspect",json={"name":"alias.pdf"}).status_code==400
        digest=hashlib.sha256(data).hexdigest()
        (volume/"inbox"/"source.pdf").write_bytes(pdf_bytes("Different input."))
        assert c.post("/api/volume/process",json={"name":"source.pdf","sha256":digest,"strategy":"layout"}).status_code==400
        assert store.list_documents()==[]
        assert c.post("/api/sessions",json={"allow_ingest":True,"document_ids":[]}).status_code==422
        assert c.post("/api/sessions",json={"allow_vision_ingest":True}).status_code==422


def call(name,args):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",parts=[
        types.Part(function_call=types.FunctionCall(name=name,args=args))]))])


def test_agent_selects_actual_method_and_queues(workspace,monkeypatch):
    store,volume,_,_=workspace
    data=pdf_bytes()
    stage(volume,"digital.pdf",data)
    digest=hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(api_v2,"model_config",lambda:{"chat":True,"vision":True})
    original=api_v2.run_agent
    seen=[]
    async def generate(**kwargs):
        names=[f.name for f in kwargs["config"].tools[0].function_declarations]
        assert "inspect_volume_source" in names
        step=len(seen)
        prev=kwargs["contents"][-1].parts[0].function_response if step else None
        v=prev.response["result"] if prev else None
        seen.append(v)
        args={"name":"digital.pdf","sha256":digest,"strategy":"pdf_text","reason":"Embedded text is sufficient."}
        if step==0:return call("queue_document_processing",args)
        if step==1:
            assert "Inspect the inbox source" in v["error"]
            return call("list_volume_files",{})
        if step==2:
            assert v["results"][0]["name"]=="digital.pdf"
            return call("inspect_volume_source",{"name":"digital.pdf"})
        if step==3:
            assert v["sample_pages"][0]["text_characters"]>0
            assert not next(m for m in v["methods"] if m["value"]=="vision")["available"]
            return call("queue_document_processing",args|{"strategy":"vision"})
        if step==4:
            assert "not authorized" in v["error"]
            return call("queue_document_processing",args)
        if step==5:
            assert v["status"]=="queued" and v["strategy"]=="pdf_text"
            return call("document_processing_status",{"document_id":v["id"]})
        assert v["status"]=="queued"
        return call("finish_analysis",{"answer":"Queued PDF text extraction; export will follow."})
    async def runner(*args,**kwargs):return await original(*args,**kwargs,generate=generate)
    monkeypatch.setattr(api_v2,"run_agent",runner)
    with TestClient(api_v2.app) as c:
        sid=c.post("/api/sessions",json={"allow_ingest":True}).json()["id"]
        r=c.post(f"/api/sessions/{sid}/messages",json={"question":"Process the staged PDF locally."})
        final=[json.loads(e.split("\ndata: ",1)[1]) for e in r.text.split("\n\n") if e.startswith("event: final\n")]
        assert final,r.text
        assert final[0]["grounding_status"]=="processing_job"
        job=final[0]["processing_jobs"][0]
        assert job["status"]=="queued" and job["reason"]=="Embedded text is sufficient."
        assert job["markdown"]["status"]=="not_exported"
        assert len(store.list_documents())==1



def test_failed_agent_turn_keeps_real_queued_job(workspace,monkeypatch):
    store,volume,_,_=workspace
    digest=stage(volume,"source.pdf",pdf_bytes())["sha256"]
    monkeypatch.setattr(api_v2,"model_config",lambda:{"chat":True,"vision":False})
    async def runner(profile,history,question,dispatch,emit,**kwargs):
        await dispatch("inspect_volume_source",{"name":"source.pdf"})
        await dispatch("queue_document_processing",{"name":"source.pdf","sha256":digest,
            "strategy":"pdf_text","reason":"Embedded text"})
        raise RuntimeError("Simulated provider failure after successful tool call")
    monkeypatch.setattr(api_v2,"run_agent",runner)
    with TestClient(api_v2.app) as c:
        sid=c.post("/api/sessions",json={"allow_ingest":True}).json()["id"]
        response=c.post(f"/api/sessions/{sid}/messages",json={"question":"Process the PDF."})
        assert "event: error" in response.text
        turn=api_v2.state.session(sid)["turns"][0]
        assert turn["status"]=="failed"
        assert turn["processing_jobs"][0]["id"]==store.list_documents()[0]["id"]


def test_retrieval_scope_does_not_mix_same_pdf_extractions(workspace):
    store,volume,_,_=workspace
    data=pdf_bytes()
    stage(volume,"source.pdf",data)
    digest=hashlib.sha256(data).hexdigest()
    with TestClient(api_v2.app) as c:
        first=c.post("/api/volume/process",json={"name":"source.pdf","sha256":digest,"strategy":"pdf_text"}).json()["id"]
        store.complete(first,ingest_v2.extract(store.claim()))
        # A second real raster extraction, which has only visual evidence.
        second=c.post("/api/volume/process",json={"name":"source.pdf","sha256":digest,"strategy":"raster"}).json()["id"]
        store.complete(second,ingest_v2.extract(store.claim()))
        assert c.post("/api/search",json={"query":"revenue"}).status_code==200
        assert c.post("/api/search",json={"query":"revenue","document_ids":["missing"]}).status_code==400
        # Native retrieval shares the original page pixels across both variants.
        from vhin.retrieval import search
        with pytest.raises(ValueError,match="Multiple processing versions"):
            search(store,"revenue","native","maxsim",root=workspace[3],document_ids=[first,second])
        # Explicit selection reports only the requested extraction.
        hits=c.post("/api/search",json={"query":"revenue","document_ids":[first]}).json()["results"]
        assert hits and all(e["document_id"]==first for e in hits)
        assert c.post("/api/search",json={"query":"revenue","document_ids":[second]}).json()["results"]==[]


def test_worker_health_and_stale_heartbeat(workspace):
    store,_,_,_=workspace
    with TestClient(api_v2.app) as c:
        health=c.get("/api/health").json()
        assert health["ingestion"]["state"]=="not_seen" and not health["services"]["ingest"]
        store.heartbeat()
        health=c.get("/api/health").json()
        assert health["ingestion"]["state"]=="online" and health["services"]["ingest"]
        with store.connect(True) as db:db.execute("UPDATE ingestion_heartbeat SET seen_at=seen_at-30")
        health=c.get("/api/health").json()
        assert health["ingestion"]["state"]=="stale" and not health["services"]["ingest"]


def test_failed_source_can_be_restored_by_duplicate_upload(workspace):
    store,_,uploads,_=workspace
    data=pdf_bytes()
    with TestClient(api_v2.app) as c:
        req={"files":{"file":("source.pdf",data)},"data":{"strategy":"pdf_text"}}
        ident=c.post("/api/documents",**req).json()["id"]
        store.claim();store.fail(ident,"Test failure")
        (uploads/ident).unlink()
        assert c.post(f"/api/documents/{ident}/retry").status_code==400
        repeated=c.post("/api/documents",**req).json()
        assert repeated["duplicate"] and repeated["id"]==ident and repeated["status"]=="failed"
        assert (uploads/ident).read_bytes()==data
        assert c.post(f"/api/documents/{ident}/retry").status_code==200
        store.complete(ident,ingest_v2.extract(store.claim()))
        assert store.document(ident)["status"]=="ready"


def test_pdf_text_empty_source_has_actionable_error(workspace):
    store,_,_,_=workspace
    with pymupdf.open() as pdf:
        pdf.new_page();data=pdf.tobytes()
    api_v2.queue_source("scan.pdf",data,"pdf_text")
    with pytest.raises(ingest_v2.SourceInputError,match="choose OCR or raster"):
        ingest_v2.extract(store.claim())


@pytest.mark.asyncio
async def test_unstarted_stream_releases_session_and_preserves_trace(workspace,monkeypatch):
    monkeypatch.setattr(api_v2,"model_config",lambda:{"chat":True,"vision":False})
    sess=api_v2.create_session(api_v2.SessionSettings())
    sid=sess["id"]
    response=await api_v2.message(sid,api_v2.Message(question="Inspect data"))
    turn=api_v2.state.session(sid)["turns"][0]["id"]
    api_v2.state.checkpoint(turn,{"trace":[{"type":"tool","name":"search_documents"}]})
    await response.background()
    saved=api_v2.state.session(sid)["turns"][0]
    assert saved["status"]=="failed" and saved["trace"]==[{"type":"tool","name":"search_documents"}]
    response=await api_v2.message(sid,api_v2.Message(question="Try again"))
    iterator=response.body_iterator
    await anext(iterator)
    await iterator.aclose()
    assert api_v2.state.session(sid)["turns"][-1]["status"]=="failed"

def test_active_version_reprocess_and_index_coverage(workspace):
    store,volume,_,_=workspace
    stage(volume,"source.pdf",pdf_bytes())
    digest=hashlib.sha256((volume/"inbox"/"source.pdf").read_bytes()).hexdigest()
    with TestClient(api_v2.app) as c:
        first=c.post("/api/volume/process",json={"name":"source.pdf","sha256":digest,"strategy":"pdf_text"}).json()["id"]
        store.complete(first,ingest_v2.extract(store.claim()))
        second=c.post(f"/api/documents/{first}/reprocess",json={}).json()["id"]
        assert second!=first and store.document(second)["generation"]==2
        assert c.post(f"/api/documents/{second}/activate").status_code==400
        assert c.post(f"/api/documents/{first}/reprocess",json={}).json()["id"]==second
        store.complete(second,ingest_v2.extract(store.claim()))
        assert store.active_ids()==[first]
        assert {e["document_id"] for e in c.post("/api/search",json={"query":"revenue"}).json()["results"]}=={first}
        assert c.post(f"/api/documents/{second}/activate").json()["active"]
        assert store.active_ids()==[second]
        assert {e["document_id"] for e in c.post("/api/search",json={"query":"revenue"}).json()["results"]}=={second}
        assert c.get(f"/api/documents/{first}/evidence").json()
        coverage=c.post("/api/index/coverage",json={}).json()
        assert coverage["eligible"]==coverage["indexed"]>0
        assert coverage["documents"][0]["document_id"]==second
        from vhin.retrieval import coverage as measure,index
        assert measure(store,"structure","dense","fixture",None)["missing"]>0
        index(store,"structure","fixture",lambda _: [1.,2.],document_ids=[second])
        assert measure(store,"structure","dense","fixture",None)["missing"]==0
        assert measure(store,"structure","dense","fixture",[first])["missing"]>0
    assert DocumentStore(store.path).active_ids()==[second]


def test_migrate_existing_version_table_without_losing_evidence(tmp_path):
    import sqlite3
    from vhin.documents import DOCUMENT_SCHEMA, SCHEMA
    dbpath=tmp_path/"old.sqlite"
    old=DOCUMENT_SCHEMA.replace(" generation INTEGER NOT NULL DEFAULT 1,\n","").replace("UNIQUE(sha256,strategy,generation)","UNIQUE(sha256,strategy)")
    db=sqlite3.connect(dbpath)
    db.executescript(old+SCHEMA[len(DOCUMENT_SCHEMA):])
    db.execute("INSERT INTO documents(id,filename,sha256,mime,strategy,status,created_at,updated_at) VALUES('old','old.pdf','hash','application/pdf','pdf_text','ready','2020-01-01','2020-01-01')")
    db.execute("INSERT INTO evidence(id,document_id,element_type,raw_text) VALUES('old-e','old','text','original')")
    db.commit();db.close()
    migrated=DocumentStore(dbpath)
    assert migrated.document("old")["generation"]==1
    assert migrated.active_ids()==["old"]
    assert migrated.evidence("old-e")["raw_text"]=="original"
    assert not migrated.register("new","old.pdf","hash","application/pdf","pdf_text",reprocess=True)["duplicate"]
    assert migrated.document("new")["generation"]==2
