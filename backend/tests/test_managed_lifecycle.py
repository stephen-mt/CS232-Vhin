"""Source-backed knowledge stays separate from curated pages."""
import pytest
from vhin.context import ContextStore, KnowledgeDraft, Scope
from vhin.learning import Candidate, Extraction, LearningSource, enqueue, process_one


def test_document_replacement_and_promotion(tmp_path, monkeypatch):
    from vhin import ontology_service as svc
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    monkeypatch.setattr(svc,"store",store)
    scope=Scope(domains=["retail"])
    def ingest(id,body):
        svc.register(svc.Document(id=id,filename="policy.pdf",sha256=id,mime="application/pdf",domain_id="retail"))
        job=svc.claim()
        svc.complete(job["job_id"],{"pages":1,"evidence":[{
            "id":id+"-ev","page_num":1,"element_type":"text","bbox":[0,0,.5,.5],
            "page_width":100,"page_height":100,"page_image_path":id+"/page.png","raw_text":body,
        }]})
        return next(x for x in store.list_items("learned") if x["source_version"]==id)
    old=ingest("first","Online returns within thirty days")
    assert store.search("thirty",scope)["results"][0]["id"]==old["id"]
    with pytest.raises(ValueError):store.review(old["id"],"certify")
    page=store.promote(old["id"])
    assert page["status"]=="draft" and page["kind"]=="page" and page["evidence"][0]["id"]=="first-ev"
    assert store.promote(old["id"])["id"]==page["id"]
    store.review(page["id"],"certify")
    new=ingest("second","Online returns within fourteen days")
    assert store.get(old["id"])["status"]=="stale"
    assert store.get(page["id"])["status"]=="certified"  # owner-governed page is not silently rewritten
    assert old["id"] not in {x["id"] for x in store.search("returns",scope)["results"]}
    assert new["id"] in {x["id"] for x in store.search("returns",scope)["results"]}
    with pytest.raises(KeyError):store.get(old["id"],scope,False,False)
    with pytest.raises(ValueError):store.promote(old["id"])


def test_queue_grounded_idempotent_bounded_snapshot(tmp_path):
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    source=LearningSource(kind="sql",domain_id="retail",assets=["sales"],source_ref="result:1",snapshot="s1",text="SELECT SUM(amount) FROM sales",automatic=True)
    assert enqueue(store,source)["queued"]
    assert enqueue(store,source.model_copy(update={"source_ref":"result:2"}))["duplicate"]
    def generate(s):
        return Extraction(proposals=[Candidate(title="Observed sales total",concept_key="sales-total",body="The observed query sums amount.",quote="SUM(amount)")])
    assert process_one(store,"s1",daily_limit=1,generate=generate)
    insight=store.list_items("learned")[0]
    assert insight["kind"]=="snippet"
    assert store.get(insight["id"])["learning_source"]["quote"]=="SUM(amount)"
    assert store.search("sales total",Scope(domains=["retail"],datasets=["sales"]))["results"]
    assert not store.search("sales total",Scope(domains=["retail"],datasets=[]))["results"]
    second=source.model_copy(update={"text":"SELECT COUNT(*) FROM sales"})
    assert enqueue(store,second)["queued"]
    assert not process_one(store,"s1",daily_limit=1,generate=lambda _:pytest.fail("Quota exceeded"))
    assert not process_one(store,"s2",daily_limit=1)
    assert store.get(insight["id"])["status"]=="stale"
    assert not store.search("sales total",Scope(domains=["retail"],datasets=["sales"]))["results"]


def test_domain_hierarchy_not_permission_inheritance(tmp_path):
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    store.domain("finance","Finance",parent_id="retail")
    assert next(x for x in store.domains() if x["id"]=="finance")["parent_id"]=="retail"
    with pytest.raises(ValueError):store.domain("retail","Retail",parent_id="finance")
    p=store.create(KnowledgeDraft(domain_id="finance",title="margin",body="finance margin",concept_key="margin"))
    store.review(p["id"],"certify")
    assert not store.search("margin",Scope(domains=["retail"]))["results"]
