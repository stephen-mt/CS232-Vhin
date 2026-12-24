import numpy as np
import pytest
from vhin.context import ContextStore, KnowledgeDraft, Scope, normalize

@pytest.fixture
def store(tmp_path):
    s=ContextStore(tmp_path/"ontology.db")
    s.domain("finance","Finance"); s.domain("hr","People")
    return s

def draft(s,domain="finance",title="Net revenue",body="recognized sales after refunds",status="certified",concept="revenue",**kw):
    v=s.create(KnowledgeDraft(domain_id=domain,title=title,body=body,concept_key=concept,**kw))
    return s.review(v["id"],"certify") if status=="certified" else v

def test_scope_before_ranking(store):
    for n in range(45): draft(store,domain="hr",title="Net revenue",concept=str(n))
    x=draft(store,assets=["orders"])
    r=store.search("net revenue",Scope(domains=["finance"],datasets=["orders"]),"keyword_strict")
    assert [a["id"] for a in r["results"]]==[x["id"]]
    assert store.search("net revenue",Scope(domains=["finance"],datasets=[]))["results"]==[]

def test_drafts_versions_conflicts(store):
    prev=draft(store)
    second=draft(store,body="another meaning")
    assert store.search("revenue")["conflicts"][0]["item_ids"]
    revised=draft(store,status="draft",supersedes_id=prev["id"],body="new definition")
    assert revised["status"]=="draft"
    assert revised["id"] not in [r["id"] for r in store.search("revenue")["results"]]
    store.review(revised["id"],"certify")
    assert store.get(prev["id"])["status"]=="deprecated"
    assert store.search("revenue")["conflicts"] # second independent definition not silently deprecated
    with pytest.raises(ValueError): store.review(revised["id"],"certify")

def test_hybrid_vector_and_authority(store):
    x=draft(store,title="Revenue",body="sale net",assets=["orders"])
    y=draft(store,title="Revenue policy",body="sale net",status="draft",concept="draft",source_kind="extracted")
    z=draft(store,domain="hr",title="Employee access",body="vacation",concept="hr")
    for ident,text,h in store.embedding_texts("text","fixture"):
        store.save_embedding(ident,"text","fixture",h,[1,0,0] if ident!=z["id"] else [0,1,0])
    r=store.search("doanh thu",Scope(domains=["finance"],datasets=["orders"]),"hybrid_authority",query_vector=[1,0,0],model="fixture")
    assert [v["id"] for v in r["results"]]==[x["id"]]
    assert r["results"][0]["score_breakdown"]["vector_score"]==pytest.approx(1)
    assert not r["vector_unavailable"]
    assert store.search("revenue")["vector_unavailable"]
    store.feedback("s","t","up",[x["id"]])
    store.feedback("s","t","up",[x["id"]])
    assert store.search("revenue")["results"][0]["score_breakdown"]["usage_boost"]>0

def test_tokens_edges_and_stale_embedding(store):
    assert {"net_revenue","net","revenue","customer","id"}.issubset(set(normalize("net_revenue customerId").split()))
    x=draft(store); y=draft(store,title="Returns",concept="returns")
    store.edge(x["id"],y["id"],"computed_from",certify=True)
    assert store.get(x["id"])["edges"][0]["kind"]=="computed_from"
    assert not store.save_embedding(x["id"],"text","fixture","bad",[1,0])

def test_personalized_graph_expansion_is_scoped(store):
    x=draft(store,title="Net revenue",body="completed sales",concept="revenue")
    y=draft(store,title="Accounting grain",body="one record per transaction",concept="grain")
    z=draft(store,domain="hr",title="People",body="payroll",concept="hr")
    store.edge(x["id"],y["id"],"defined_by",certify=True)
    store.edge(x["id"],z["id"],"related_to",certify=True)
    scope=Scope(domains=["finance"],datasets=[])
    plain=store.search("revenue",scope,"hybrid_text")
    ranked=store.search("revenue",scope,"multimodal_ontorank")
    assert [i["id"] for i in plain["results"]]==[x["id"]]
    assert [i["id"] for i in ranked["results"]]==[x["id"],y["id"]]
    assert ranked["results"][1]["score_breakdown"]["graph_expansion"]==1
    assert ranked["results"][1]["score_breakdown"]["personalized_graph_score"]>0

def test_media_enrichment_is_not_in_text_baseline(store, monkeypatch):
    from vhin import ontology_service as svc
    monkeypatch.setattr(svc, "store", store)
    svc.register(svc.Document(id="doc",filename="fixture.pdf",sha256="abcd",mime="application/pdf",domain_id="finance"))
    job=svc.claim()
    svc.complete(job["job_id"], {"pages":1,"evidence":[{
        "id":"crop","page_num":1,"element_type":"picture","bbox":[0.1,0.1,0.5,0.5],
        "page_width":100,"page_height":100,"page_image_path":"doc/page.png",
        "raw_text":"Figure one","summary":"scarlet tamper seal","vision_enriched":True,
    }]})
    item=store.list_items("learned")[0]
    assert "scarlet" not in item["body"]
    with pytest.raises(ValueError): store.review(item["id"],"certify")
    scope=Scope(domains=["finance"])
    assert store.search("scarlet",scope,"hybrid_text")["results"]==[]
    assert store.search("scarlet",scope,"multimodal_hybrid")["results"][0]["id"]==item["id"]


def test_hidden_domains_cannot_influence_bm25_scores(store):
    scope=Scope(domains=["finance"])
    draft(store,title="Revenue",body="revenue after refunds",concept="a")
    draft(store,title="Refunds",body="refunds refunds revenue",concept="b")
    before=store.search("revenue refunds",scope,"hybrid_text")
    for n in range(40):
        draft(store,domain="hr",title="Revenue revenue",body="revenue "*20,concept="private"+str(n))
    after=store.search("revenue refunds",scope,"hybrid_text")
    assert [(x["id"],x["score_breakdown"]["bm25_score"]) for x in before["results"]]==[(x["id"],x["score_breakdown"]["bm25_score"]) for x in after["results"]]
