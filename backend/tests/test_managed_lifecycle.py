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


def test_authority_resolution_and_real_usage(tmp_path):
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    scope=Scope(domains=["retail"],datasets=["sales"])
    with store.connect(True) as db:
        observed=store._learned(db,KnowledgeDraft(domain_id="retail",title="Old observed turnover",concept_key="revenue",body="turnover includes refunds",kind="snippet",source_kind="extracted",assets=["sales"]),"sql:a","a")
    approved=store.create(KnowledgeDraft(domain_id="retail",title="Approved revenue",concept_key="revenue",body="Completed transactions only",assets=["sales"]))
    store.review(approved["id"],"certify")
    baseline=store.search("turnover",scope,"hybrid_text")
    assert [i["id"] for i in baseline["results"]]==[observed]
    ranked=store.search("turnover",scope,"multimodal_ontorank")
    assert ranked["results"][0]["id"]==approved["id"]
    assert ranked["resolutions"][0]["learned_id"]==observed
    search=store.record_search("turnover",scope,ranked)
    assert store.record_usage("session","turn",scope,[search],[approved["id"],"fake"])["used_ids"]==[approved["id"]]
    store.record_usage("session","turn",scope,[search],[observed])
    metrics=store.usage_overview()
    assert metrics["searches"]==metrics["cited_turns"]==1
    assert metrics["top_knowledge"][0]["id"]==approved["id"]
    assert store.search("Approved revenue",scope)["results"][0]["score_breakdown"]["citation_sessions"]==1
    assert not store.record_usage("other","turn",Scope(domains=["retail"]),[search],[approved["id"]])["used_ids"]


def test_direct_conflict_scope_and_promotion_target(tmp_path):
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    scope=Scope(domains=["retail"],datasets=["sales"])
    def page(body,assets):
        p=store.create(KnowledgeDraft(domain_id="retail",title="Return window",concept_key="returns",body=body,assets=assets))
        return store.review(p["id"],"certify")
    first=page("14 days",["sales"])
    second=page("30 days",["sales","returns"])
    assert not store.get(first["id"],scope)["conflicts"]
    assert set(store.get(first["id"],Scope(domains=["retail"],datasets=["sales","returns"]))["conflicts"][0]["item_ids"])=={first["id"],second["id"]}
    with store.connect(True) as db:
        snippet=store._learned(db,KnowledgeDraft(domain_id="retail",title="Policy source",body="21 days",concept_key="evidence-1",assets=["sales"],kind="snippet",source_kind="extracted"),"doc:1","a")
    promoted=store.promote(snippet,"returns",first["id"])
    assert promoted["concept_key"]=="returns" and promoted["supersedes_id"]==first["id"]
    assert store.promote(snippet,"returns",first["id"])["id"]==promoted["id"]
    with pytest.raises(ValueError):store.promote(snippet,"different")
    store.review(promoted["id"],"certify")
    assert store.get(first["id"])["status"]=="deprecated"
    assert not store.get(promoted["id"],scope)["conflicts"]


def test_future_supersession_keeps_current_policy(tmp_path):
    from datetime import date,timedelta
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    day=(date.today()+timedelta(days=30)).isoformat()
    first=store.create(KnowledgeDraft(domain_id="retail",title="Return window",concept_key="returns",body="14 days"))
    store.review(first["id"],"certify")
    new=store.create(KnowledgeDraft(domain_id="retail",title="Return window",concept_key="returns",body="30 days",supersedes_id=first["id"],valid_from=day))
    store.review(new["id"],"certify")
    assert [i["id"] for i in store.search("return window")["results"]]==[first["id"]]
    assert [i["id"] for i in store.search("return window",as_of=day)["results"]]==[new["id"]]
    assert not store.search("return window",as_of=day)["conflicts"]


def test_dated_history_and_canonical_concept(tmp_path):
    from datetime import date, timedelta
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    old_date=(date.today()-timedelta(days=10)).isoformat()
    first=store.create(KnowledgeDraft(domain_id="retail",title="Net revenue",concept_key="NET_Revenue",body="Old definition",valid_from=old_date))
    store.review(first["id"],"certify")
    new=store.create(KnowledgeDraft(domain_id="retail",title="Net revenue",concept_key="net revenue",body="Current definition",supersedes_id=first["id"]))
    store.review(new["id"],"certify")
    assert store.get(new["id"])["concept_key"]=="net-revenue"
    historical=store.search("net revenue",Scope(domains=["retail"]),as_of=old_date)["results"]
    assert [x["id"] for x in historical]==[first["id"]]
    assert historical[0]["current_status"]=="deprecated"
    assert [x["id"] for x in store.search("net revenue")["results"]]==[new["id"]]


def test_partial_upload_preserves_complete_source(tmp_path,monkeypatch):
    from vhin import ontology_service as svc
    store=ContextStore(tmp_path/"ontology.db")
    store.domain("retail","Retail")
    monkeypatch.setattr(svc,"store",store)
    def ingest(ident,quality,body):
        svc.register(svc.Document(id=ident,filename="policy.pdf",sha256=ident,mime="application/pdf",domain_id="retail"))
        job=svc.claim()
        svc.complete(job["job_id"],{"pages":1,"processing":{"quality":quality},"evidence":[{
            "id":ident+"-ev","page_num":1,"element_type":"text","bbox":[0,0,.5,.5],
            "page_width":100,"page_height":100,"page_image_path":ident+"/page.png","raw_text":body}]})
    ingest("original","complete","original return policy")
    ingest("partial","partial","partial return policy")
    assert [i["source_version"] for i in store.list_items("learned")]==["original"]
    assert next(d for d in svc.documents() if d["id"]=="partial")["processing"]["held_previous_version"]
    ingest("replacement","complete","replacement return policy")
    assert [i["source_version"] for i in store.list_items("learned")]==["replacement"]
