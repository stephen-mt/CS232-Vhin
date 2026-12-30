import hashlib
import json
from pathlib import Path

import duckdb
import pymupdf
import pytest
from fastapi.testclient import TestClient

from vhin import api_v2, ingest_v2, warehouse
from vhin.documents import DocumentStore, representation
from vhin.extraction import ExtractionRequest, ExtractionField, new_run, claim_run, recover_runs, process_run, validate_candidates, get_run
from vhin.publication import publish, combined_manifest
from vhin.ontology import Ontology
from vhin.workspace import Workspace


def actual_document(store, uploads, evidence, ident, text):
    with pymupdf.open() as pdf:
        page=pdf.new_page()
        page.insert_text((40,50),text)
        data=pdf.tobytes()
    (uploads/ident).write_bytes(data)
    store.register(ident,ident+".pdf",hashlib.sha256(data).hexdigest(),"application/pdf","pdf_text")
    job=store.claim()
    assert job["id"]==ident
    store.complete(ident,ingest_v2.extract(job))
    return next(e for e in store.document_evidence(ident) if e["element_type"]=="text")


@pytest.fixture
def setup(tmp_path,monkeypatch):
    uploads=tmp_path/"uploads";uploads.mkdir()
    images=tmp_path/"evidence";images.mkdir()
    store=DocumentStore(tmp_path/"documents.db")
    monkeypatch.setattr(ingest_v2,"UPLOADS",uploads)
    monkeypatch.setattr(ingest_v2,"EVIDENCE",images)
    monkeypatch.setattr(api_v2,"store",store)
    monkeypatch.setattr(api_v2,"state",Workspace(tmp_path/"sessions.db"))
    monkeypatch.setenv("VHIN_PUBLICATIONS",str(tmp_path/"pub"))
    monkeypatch.setenv("GEMINI_MODEL","fixture-only")
    monkeypatch.setattr(api_v2,"model_config",lambda:{"chat":True})
    return store,uploads,images,tmp_path/"pub"


def test_actual_pdf_to_queryable_duckdb_with_provenance(setup,tmp_path,monkeypatch):
    store,uploads,images,root=setup
    a=actual_document(store,uploads,images,"invoice-a","Total: 1,250.50 VND; Due: 2026-12-30")
    b=actual_document(store,uploads,images,"invoice-b","Total: 500.00 VND; Due: 2027-01-02")
    bad=actual_document(store,uploads,images,"invoice-c","Total: unreadable; Due: unknown")
    schema={"name":"invoices","document_ids":["invoice-a","invoice-b","invoice-c"],"fields":[
        {"name":"amount","type":"decimal","description":"Invoice total"},
        {"name":"due","type":"date","description":"Payment due date"}]}
    with TestClient(api_v2.app) as c:
        queued=c.post("/api/extractions",json=schema)
        assert queued.status_code==200,queued.text
        ident=queued.json()["id"]
        assert c.post(f"/api/extractions/{ident}/publish").status_code==400
        job=claim_run(store)
        assert job["id"]==ident
        calls=[]
        def fixture(model,fields,context):
            assert model=="fixture-only"
            item=json.loads(context)[0];eid=item["evidence_id"];quote=item["content"]
            calls.append(eid)
            if eid==bad["id"]:
                return [{"name":"amount","value":"999","quote":quote,"representation":"raw_text","evidence_id":eid}]
            value,due=("1,250.50","2026-12-30") if eid==a["id"] else ("500.00","2027-01-02")
            return [{"name":name,"value":literal,"evidence_id":eid,"quote":quote,"representation":"raw_text"}
                    for name,literal in (("amount",value),("due",due))]
        result=process_run(store,job,request_model=fixture)
        assert len(calls)==3 and result["accepted"]==2 and result["status"]=="completed"
        assert result["rows"][2]["fields"][0]["status"]=="invalid"
        assert c.post(f"/api/extractions/{ident}/publish").status_code==400
        for doc in ("invoice-a","invoice-b"):
            reviewed=c.post(f"/api/extractions/{ident}/review/{doc}",json={"decision":"include"})
            assert reviewed.status_code==200,reviewed.text
        p=c.post(f"/api/extractions/{ident}/publish")
        assert p.status_code==200,p.text
        pub=p.json();table=pub["table"];prov=pub["evidence_table"]
        assert pub["accepted"]==2 and pub["rejected"]==1
        assert c.post(f"/api/extractions/{ident}/publish").json()==pub
        assert c.get(f"/api/extractions/{ident}").json()["publication"]["table"]==table
    base=tmp_path/"base";base.mkdir()
    db=duckdb.connect(str(base/"snapshot.duckdb"))
    db.execute("CREATE TABLE payments(document_id VARCHAR, paid DECIMAL(24,6))")
    db.execute("INSERT INTO payments VALUES ('invoice-a',100),('invoice-b',50)")
    db.close()
    base_manifest={"snapshot_id":"base-123","last_updated_at":"2026-12-30","tables":{"payments":{"row_count":2,"columns":[{"name":"document_id","type":"VARCHAR"},{"name":"paid","type":"DECIMAL(24,6)"}]}}}
    (base/"manifest.json").write_text(json.dumps(base_manifest))
    monkeypatch.setenv("VHIN_SNAPSHOT_DIR",str(base))
    with TestClient(warehouse.app) as wh:
        m=wh.get("/manifest").json()
        assert m["base_snapshot_id"]=="base-123" and m["snapshot_id"]!="base-123"
        assert wh.post("/execute",json={"sql":f"SELECT SUM(amount) FROM {table}","allowed":[table],"expected_snapshot_id":"base-123"}).status_code==409
        r=wh.post("/execute",json={"sql":f"SELECT SUM(i.amount-p.paid) FROM {table} i JOIN payments p ON i.document_id=p.document_id","allowed":[table,"payments"],"expected_snapshot_id":m["snapshot_id"]}).json()
        assert r["rows"]==[[1600.5]],r
        r=wh.post("/execute",json={"sql":f"SELECT evidence_id,source_literal FROM {prov} WHERE field_name='amount' ORDER BY document_id","allowed":[prov]}).json()
        assert r["rows"]==[[a["id"],"1,250.50"],[b["id"],"500.00"]]
        assert wh.post("/execute",json={"sql":f"SELECT * FROM {table} JOIN read_csv('/etc/passwd') ON TRUE","allowed":[table]}).status_code==400
        async def warehouse_request(method,path,data=None,**kwargs):
            from fastapi import HTTPException
            response=wh.request(method,path,json=data)
            if response.status_code>=400:raise HTTPException(response.status_code,response.json().get("detail"))
            return response.json()
        monkeypatch.setattr(api_v2,"warehouse",warehouse_request)
        async def runner(profile,history,question,dispatch,emit,**kwargs):
            assert "read_extracted_field_evidence" in profile["tools"]
            asset=await dispatch("ontology_get_asset",{"asset_id":"dataset:"+table})
            assert asset["provenance_table"]==prov
            result=await dispatch("execute_sql",{"sql":f"SELECT amount FROM {table} WHERE document_id='invoice-a'"})
            assert result["rows"]==[[1250.5]]
            evidence=await dispatch("read_extracted_field_evidence",{"asset_id":"dataset:"+table,"document_id":"invoice-a","field_name":"amount"})
            assert evidence["validation_status"]=="source_matched" and evidence["source_literal"]=="1,250.50"
            return await dispatch("finish_analysis",{"answer":"Invoice total 1,250.50","evidence_ids":[a["id"]],"ontology_ids":["dataset:"+table],"result_id":result["id"]})
        monkeypatch.setattr(api_v2,"run_agent",runner)
        with TestClient(api_v2.app) as c:
            full=c.post("/api/sessions",json={}).json()["id"]
            restricted=c.post("/api/sessions",json={"document_ids":["invoice-a"]}).json()["id"]
            assert c.post(f"/api/sessions/{restricted}/sql",json={"sql":f"SELECT * FROM {table}"}).status_code==400
            allowed=c.post(f"/api/sessions/{full}/sql",json={"sql":f"SELECT count(*) FROM {table}"})
            assert allowed.status_code==200 and allowed.json()["rows"]==[[2]]
            turn=c.post(f"/api/sessions/{full}/messages",json={"question":"What is the amount and source for invoice A?"})
            finals=[json.loads(e.split("\ndata: ",1)[1]) for e in turn.text.split("\n\n") if e.startswith("event: final\n")]
            assert finals,turn.text
            assert finals[0]["grounding_status"]=="executed_result"
            assert finals[0]["evidence_ids"]==[a["id"]]
    catalog=Ontology(m,store.list_documents(),metrics={})
    asset=catalog.get("dataset:"+table)
    assert asset["provenance_table"]==prov and asset["grain"]=="One accepted record per source document"
    assert sum(x["kind"]=="derived_from" for x in asset["relationships"])==2
    assert a["id"] in {v["id"] for v in store.document_evidence("invoice-a")}
    # The original base file was never modified by publication or querying.
    db=duckdb.connect(str(base/"snapshot.duckdb"),read_only=True)
    assert db.execute("SHOW TABLES").fetchall()==[("payments",)]
    db.close()


def test_reject_invalid_types_duplicate_fields_and_unverified_source():
    fields=[ExtractionField(name="total",type="decimal",description="Total"),ExtractionField(name="due",type="date",description="Due date",required=False)]
    ev={"id":"e","page_num":1,"bbox":[0,0,1,1],"raw_text":"Total 1200.00. Due 01/02/2026","summary":"Other chart 900"}
    candidate=lambda name,value,quote,rep="raw_text": {"name":name,"value":value,"quote":quote,"evidence_id":"e","representation":rep}
    for bad in [candidate("total","12","Total 1200.00"),candidate("total","1200.00","Forged quote"),
                candidate("total","900","Other chart 900","summary"),candidate("total","1e3","Total 1200.00")]:
        out,valid=validate_candidates(fields,[ev],[bad])
        assert not valid and out[0]["status"]=="invalid"
    out,valid=validate_candidates(fields,[ev],[candidate("total","1200.00","Total 1200.00"),candidate("due","01/02/2026","Due 01/02/2026")])
    assert not valid and out[1]["status"]=="invalid"
    adjacent=ev|{"summary":"Chart only.\nNearby page context: Other chart 900"}
    out,valid=validate_candidates(fields,[adjacent],[candidate("total","900","Other chart 900","summary")],True)
    assert not valid
    out,valid=validate_candidates(fields,[ev],[candidate("total","900","Other chart 900","summary"),{"name":"due","value":None}],True)
    assert valid and out[0]["status"]=="visual_transcription" and out[1]["status"]=="missing"
    out,valid=validate_candidates(fields,[ev],[candidate("total","1200.00","Total 1200.00.")])
    assert not valid and out[1]["status"]=="invalid"
    out,valid=validate_candidates(fields,[ev],[candidate("total","1200.00","Total 1200.00."),{"name":"due","value":None}])
    assert valid
    with pytest.raises(ValueError,match="Malformed"):
        validate_candidates(fields,[ev],[{"name":"due"}])
    with pytest.raises(ValueError,match="unrequested"):
        validate_candidates(fields,[ev],[{"name":"other","value":None}])
    out,valid=validate_candidates(fields,[ev],[candidate("total","1200.00","Total 1200.00")]*2)
    assert not valid and out[0]["status"]=="invalid"


def test_resume_checkpoint_without_repeating_model_calls(setup):
    store,uploads,images,_=setup
    a=actual_document(store,uploads,images,"doc-a","Name Alpha")
    b=actual_document(store,uploads,images,"doc-b","Name Beta")
    q=ExtractionRequest(name="names",document_ids=["doc-a","doc-b"],fields=[{"name":"name","description":"Name"}])
    r=new_run(store,q,"fixture")
    job=claim_run(store)
    def crash_after_first(model,fields,context):
        e=json.loads(context)[0]
        if e["evidence_id"]==b["id"]:raise KeyboardInterrupt
        return [{"name":"name","value":"Alpha","quote":e["content"],"evidence_id":e["evidence_id"],"representation":"raw_text"}]
    with pytest.raises(KeyboardInterrupt):process_run(store,job,request_model=crash_after_first)
    assert get_run(store,r["id"])["processed"]==1
    recover_runs(store)
    job=claim_run(store)
    seen=[]
    def finish(model,fields,context):
        e=json.loads(context)[0];seen.append(e["evidence_id"])
        return [{"name":"name","value":"Beta","quote":e["content"],"evidence_id":e["evidence_id"],"representation":"raw_text"}]
    assert process_run(store,job,request_model=finish)["accepted"]==2
    assert seen==[b["id"]]


def test_chart_persistence_does_not_change_retrieval_representation(setup):
    store,_,_,_=setup
    store.register("doc","chart.pdf","a"*64,"application/pdf","vision")
    chart={"title":"Sales","kind":"bar","series":[{"name":"Revenue","points":[{"category":"Jan","value":1200}]}]}
    ev={"id":"chart","page_num":1,"element_type":"picture","bbox":[0,0,1,1],"page_width":400,"page_height":400,
        "page_image_path":"doc/pages/page_1.png","crop_image_path":"doc/crops/chart.png","raw_text":"","summary":"Sales chart", "chart_data":chart}
    store.complete("doc",{"pages":1,"evidence":[ev]})
    saved=store.evidence("chart")
    assert saved["chart_data"]==chart
    assert representation(saved,"vision")=="Sales chart"


def test_vision_schema_validates_separately_from_description(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from PIL import Image
    from vhin import media_ingest, provider
    path=tmp_path/"source.png"
    Image.new("RGB",(30,30),"white").save(path)
    chart={"title":"Sales","kind":"bar","series":[{"name":"Revenue","points":[{"category":"Jan","value":1200},{"category":"Feb","value":None}]}]}
    invalid={"kind":"bar","series":[{"name":"Revenue","points":[{"category":"Jan","value":None}]}]}
    payload=[{"region_id":"valid","content":"Sales chart: Jan 1200, Feb unreadable","chart_data":chart},
             {"region_id":"invalid","content":"Unreadable values","chart_data":invalid}]
    def generate(**kwargs):
        assert kwargs["model"]=="fixture-vision"
        return SimpleNamespace(text=json.dumps(payload))
    monkeypatch.setattr(provider,"client",lambda:SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    monkeypatch.setenv("GEMINI_VISION_MODEL","fixture-vision")
    entries=[{"id":i,"element_type":"picture","bbox":[0,0,1,1],"crop_image_path":path.name} for i in ("valid","invalid")]
    out=media_ingest.vision_batch(path,entries,tmp_path)
    assert out["valid"]["chart_data"]["series"][0]["points"][1]["value"] is None
    assert out["invalid"]["chart_data"] is None and out["invalid"]["summary"]=="Unreadable values"


def test_publish_and_reuse_recheck_persisted_values(setup):
    from copy import deepcopy
    from vhin.extraction import reusable_records, VALIDATION_VERSION
    store,uploads,images,root=setup
    ev=actual_document(store,uploads,images,"invoice","Amount 1200")
    request=ExtractionRequest(name="invoices", document_ids=["invoice"], fields=[
        {"name":"amount","type":"integer","description":"Amount"},
        {"name":"note","description":"Optional note","required":False}
    ], reuse_results=True)
    new_run(store,request,"fixture")
    complete=process_run(store,claim_run(store),lambda *_:[
        {"name":"amount","value":"1200","evidence_id":ev["id"],"representation":"raw_text","quote":"Amount 1200"},
        {"name":"note","value":None}
    ])
    assert not complete["publishable"]
    from vhin.extraction import review_record, ReviewRequest
    complete=review_record(store,complete["id"],"invoice",ReviewRequest(decision="include"))
    assert complete["publishable"]
    assert complete["rows"][0]["validation_version"]==VALIDATION_VERSION
    assert "invoice" in reusable_records(store,request,"fixture")
    stale=deepcopy(complete);stale["rows"][0].pop("validation_version")
    with pytest.raises(ValueError,match="predates"):
        publish(root,stale,store)
    tampered=deepcopy(complete);tampered["rows"][0]["fields"][0]["value"]="9000"
    with pytest.raises(ValueError,match="failed source validation"):
        publish(root,tampered,store)
    with store.connect(True) as db:
        db.execute("UPDATE extraction_runs SET rows=? WHERE id=?",(json.dumps(tampered["rows"]),complete["id"]))
    assert not reusable_records(store,request,"fixture")
    assert not list(root.glob("*.duckdb"))
    assert publish(root,complete,store)["accepted"]==1
    # Already published immutable data remains available after validation upgrades.
    assert publish(root,stale,store)["accepted"]==1


def test_scope_and_fifo_worker_queue(setup):
    from vhin import classification
    store,uploads,images,_=setup
    actual_document(store,uploads,images,"invoice","Amount 1200")
    with TestClient(api_v2.app) as c:
        for path in ("/api/search","/api/sessions","/api/index"):
            payload={"document_ids":["missing"]}
            if path=="/api/search":payload.update(query="amount")
            if path=="/api/index":payload.update(ranker="dense")
            assert c.post(path,json=payload).status_code==400
        assert c.post("/api/sessions",json={"document_ids":["invoice","invoice"]}).status_code==400
    request=classification.ClassificationRequest(name="types", document_ids=["invoice"],
        labels=[{"name":"invoice","description":"Invoice"},{"name":"other","description":"Other"}])
    c=classification.new_run(store,request,"fixture")
    x=new_run(store,ExtractionRequest(name="amounts",document_ids=["invoice"],fields=[{"name":"amount","description":"Amount"}]),"fixture")
    store.register("new","new.pdf","hash","application/pdf","pdf_text")
    with store.connect(True) as db:
        db.execute("UPDATE classification_runs SET created_at='2026-01-01' WHERE id=?",(c["id"],))
        db.execute("UPDATE extraction_runs SET created_at='2026-01-02' WHERE id=?",(x["id"],))
        db.execute("UPDATE documents SET created_at='2026-01-03' WHERE id='new'")
    assert store.next_job_kind()=="classification"
    classification.claim_run(store)
    assert store.next_job_kind()=="extraction"
    claim_run(store)
    assert store.next_job_kind()=="document"


def test_review_correction_exclusion_and_checkpoint(setup):
    from vhin.extraction import reusable_records
    store,uploads,images,root=setup
    ev=actual_document(store,uploads,images,"first","Subtotal 100. Total 120.")
    other=actual_document(store,uploads,images,"second","Total 200.")
    request=ExtractionRequest(name="review_totals",document_ids=["first","second"],fields=[
        {"name":"amount","type":"integer","description":"Final total"}],reuse_results=True)
    ident=new_run(store,request,"fixture")["id"]
    def model(_,fields,context):
        item=json.loads(context)[0]
        return [{"name":"amount","value":"100" if item["evidence_id"]==ev["id"] else "200",
                 "evidence_id":item["evidence_id"],"representation":"raw_text",
                 "quote":"Subtotal 100." if item["evidence_id"]==ev["id"] else "Total 200."}]
    paused=process_run(store,claim_run(store),model,max_documents=1)
    assert paused["status"]=="queued" and paused["processed"]==1
    # A waiting ingestion job is older than the yielded batch's next slice.
    store.register("waiting","waiting.pdf","waiting-hash","application/pdf","pdf_text")
    with store.connect(True) as db:
        db.execute("UPDATE documents SET created_at='2000-01-01' WHERE id='waiting'")
    assert store.next_job_kind()=="document"
    run=process_run(store,claim_run(store),model,max_documents=1)
    assert run["status"]=="completed" and run["accepted"]==2 and not run["publishable"]
    with TestClient(api_v2.app) as client:
        url=f"/api/extractions/{ident}/review/"
        sources=client.get(url+"first/sources").json()
        assert any("Total 120." in e["representations"]["raw_text"] for e in sources)
        assert client.get(url+"missing/sources").status_code==400
        bad={"name":"amount","value":"120","evidence_id":other["id"],"representation":"raw_text","quote":"Total 120."}
        assert client.post(url+"first",json={"decision":"include","candidates":[bad]}).status_code==400
        corrected=bad|{"evidence_id":ev["id"]}
        response=client.post(url+"first",json={"decision":"include","candidates":[corrected]})
        assert response.status_code==200,response.text
        row=response.json()["rows"][0]
        assert row["model_fields"][0]["value"]=="100" and row["fields"][0]["value"]=="120"
        assert not response.json()["publishable"]
        reviewed=client.post(url+"second",json={"decision":"exclude"}).json()
        assert reviewed["publishable"] and reviewed["included"]==1
        assert not reusable_records(store,request,"fixture")
        published=client.post(f"/api/extractions/{ident}/publish").json()
        assert published["accepted"]==1 and published["corrected_records"]==1
        assert client.post(url+"second",json={"decision":"include"}).status_code==400
    with duckdb.connect(str(root/(ident+".duckdb")),read_only=True) as db:
        assert db.execute("SELECT amount FROM "+published["table"]).fetchall()==[(120,)]
        assert db.execute("SELECT review_status FROM "+published["evidence_table"]).fetchall()==[("corrected",)]
