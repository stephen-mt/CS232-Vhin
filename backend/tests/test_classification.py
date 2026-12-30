import json

import pytest
from fastapi.testclient import TestClient

from vhin import api_v2, classification, extraction
from vhin.ontology import Ontology
from test_information_extraction import setup, actual_document


def taxonomy(ids, **kwargs):
    return classification.ClassificationRequest(
        name="procurement", document_ids=ids,
        labels=[{"name":"invoice","description":"A demand for payment"},
                {"name":"contract","description":"An executed agreement"}], **kwargs)


def prediction(label, context):
    e = json.loads(context)[0]
    return {"label":label, "evidence_id":e["evidence_id"],
            "representation":e["representation"], "quote":e["content"]}


def test_document_classification_to_catalog_and_extraction(setup, monkeypatch):
    store, uploads, images, root = setup
    invoice = actual_document(store,uploads,images,"bill","Invoice number INV-123; Amount 500.")
    contract = actual_document(store,uploads,images,"agreement","Agreement signed by both parties.")
    actual_document(store,uploads,images,"mystery","A blank cover sheet")
    request = taxonomy(["bill","agreement","mystery"])
    with TestClient(api_v2.app) as client:
        r = client.post("/api/classifications",json=request.model_dump())
        assert r.status_code == 200,r.text
        run = classification.claim_run(store)
        seen = []
        def model(model, labels, context):
            e=json.loads(context)[0]
            seen.append(e["evidence_id"])
            if e["evidence_id"]==invoice["id"]:return prediction("invoice",context)
            if e["evidence_id"]==contract["id"]:return prediction("contract",context)
            return {"label":None}
        result = classification.process_run(store,run,model)
        assert result["counts"]=={"invoice":1,"contract":1,"unknown":1,"failed":0}
        assert len(seen)==3
        assert client.get("/api/classifications/"+r.json()["id"]).json()==result
        assert {d["id"]:d["classification"]["label"] for d in client.get("/api/documents").json()}=={"bill":"invoice","agreement":"contract","mystery":None}
        # Same version/definition/model never calls the model again.
        classification.new_run(store,request,"fixture-only")
        repeated = classification.process_run(store,classification.claim_run(store),
                    lambda *args:pytest.fail("reused record called model"))
        assert all(r["reused"] for r in repeated["rows"])
        # Changing model or disabling reuse does call the provider.
        classification.new_run(store,taxonomy(["bill"],reuse_results=False),"fixture-only")
        failed = classification.process_run(store,classification.claim_run(store),
                    lambda *args:{"label":"invoice","quote":"not in source"})
        assert failed["counts"]["failed"]==1
        assert classification.annotations(store)["bill"]["label"]=="invoice"
        # Ontology respects session scope, and quote is independently resolvable.
        catalog=Ontology({},store.list_documents(),document_ids=["bill"],metrics={})
        catalog.attach_classifications(classification.annotations(store),store.evidence)
        result=catalog.lookup("invoice",kind="document")
        assert [r["id"] for r in result["results"]]==["document:bill"]
        asset=catalog.get("document:bill",tool_view=True)
        assert asset["classification"]["label"]=="invoice"
        assert asset["evidence_links"][0]["id"]==invoice["id"]
        assert not catalog.lookup("contract",kind="document")["results"]
        # Class group feeds an actual schema extraction and publication.
        q=extraction.ExtractionRequest(name="invoices",document_ids=["bill"],fields=[
            {"name":"amount","type":"integer","description":"Invoice amount"}])
        e=client.post("/api/extractions",json=q.model_dump()).json()
        def extract_model(model,fields,context):
            item=json.loads(context)[0]
            return [{"name":"amount","value":"500","evidence_id":item["evidence_id"],
                     "representation":"raw_text","quote":"Amount 500."}]
        assert extraction.process_run(store,extraction.claim_run(store),extract_model)["accepted"]==1
        assert client.post("/api/extractions/"+e["id"]+"/review/bill",json={"decision":"include"}).status_code==200
        publication=client.post("/api/extractions/"+e["id"]+"/publish").json()
        assert publication["accepted"]==1
        import duckdb
        with duckdb.connect(str(root/(e["id"]+".duckdb")),read_only=True) as db:
            assert db.execute("SELECT amount FROM "+publication["table"]).fetchall()==[(500,)]
        q.reuse_results=True
        extraction.new_run(store,q,"fixture-only")
        run=extraction.process_run(store,extraction.claim_run(store),lambda *a:pytest.fail("reused accepted record called model"))
        assert run["rows"][0]["reused_from"]==e["id"]
        assert run["accepted"]==1


def test_classification_checkpoint_abstention_and_invalid_prediction(setup):
    store,uploads,images,_=setup
    a=actual_document(store,uploads,images,"a","Invoice 1")
    b=actual_document(store,uploads,images,"b","Agreement 2")
    classification.new_run(store,taxonomy(["a","b"]),"fixture")
    def interrupted(model,labels,context):
        if json.loads(context)[0]["evidence_id"]==b["id"]:raise KeyboardInterrupt
        return prediction("invoice",context)
    with pytest.raises(KeyboardInterrupt):
        classification.process_run(store,classification.claim_run(store),interrupted)
    assert classification.annotations(store)=={}
    classification.recover_runs(store)
    def resumed(model,labels,context):
        assert json.loads(context)[0]["evidence_id"]==b["id"]
        return {"label":None}
    result=classification.process_run(store,classification.claim_run(store),resumed)
    assert result["counts"]["unknown"]==1
    assert classification.annotations(store)["a"]["label"]=="invoice"
    # Explicit abstention clears the prior label.
    classification.new_run(store,taxonomy(["a"],reuse_results=False),"fixture")
    classification.process_run(store,classification.claim_run(store),lambda *a:{"label":None})
    assert classification.annotations(store)["a"]["label"] is None
    req=taxonomy(["b"])
    for bad in [
        {"label":"other","quote":"Agreement 2","evidence_id":b["id"],"representation":"raw_text"},
        {"label":"contract","quote":"Agreement 2","evidence_id":a["id"],"representation":"raw_text"},
        {"label":"contract","quote":"forged","evidence_id":b["id"],"representation":"raw_text"},
        {"label":"contract","quote":"Agreement 2","evidence_id":b["id"],"representation":"summary"},
    ]:
        assert classification.validate_prediction(req.labels,[b],bad,False)["status"]=="failed"
    with pytest.raises(ValueError):
        taxonomy(["a","a"])
    with pytest.raises(ValueError):
        classification.ClassificationRequest(name="test", document_ids=["a"], labels=[
            {"name":"failed","description":"A"},{"name":"invoice","description":"B"}])


def test_batched_context_no_silent_truncation_and_conflicts(monkeypatch):
    monkeypatch.setattr(extraction,"MAX_CONTEXT",190)
    entries = [{"id":f"e{i}","page_num":i,"bbox":[0,0,1,1],"raw_text":f"Amount: {i}."+" Heading"*6}
               for i in (1,2)]
    batches=extraction.context_batches(entries,False)
    assert len(batches)==2
    assert all(len(ctx)<=190 for _,ctx in batches)
    assert [json.loads(ctx)[0]["evidence_id"] for _,ctx in batches]==["e1","e2"]
    fields=[extraction.ExtractionField(name="amount",type="integer",description="Total")]
    checked=[]
    for i,(members,ctx) in enumerate(batches,1):
        e=json.loads(ctx)[0]
        cells,_=extraction.validate_candidates(fields,members,[{"name":"amount","value":str(i),
            "quote":f"Amount: {i}.","evidence_id":e["evidence_id"],"representation":"raw_text"}])
        checked.append(cells)
    merged,accepted=extraction.merge_fields(fields,checked)
    assert not accepted and "Conflicting values" in merged[0]["reason"]
    missing,_=extraction.validate_candidates(fields,entries,[{"name":"amount","value":None}])
    merged,accepted=extraction.merge_fields(fields,[missing,checked[1]])
    assert accepted and merged[0]["value"]=="2"
    monkeypatch.setattr(extraction,"MAX_CONTEXT_BATCHES",1)
    with pytest.raises(ValueError,match="more than"):
        extraction.context_batches(entries,False)
    with pytest.raises(ValueError,match="region exceeds"):
        extraction.context_batches([entries[0]|{"raw_text":"x"*250}],False)
