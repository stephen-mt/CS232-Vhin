"""Behavioral regressions for versioned trust, domain and source-backed context."""
import json
import pytest

from vhin.context_rank import RankingProfile, RankingWeights, authority, rank_context
from vhin.knowledge import (
    KnowledgeStore, PageInput, SnippetClaim, attach_pages, attach_snippets,
    catalog_source, page_record, available, snippet_record,
)
from vhin.learning import Claims, learn
from vhin.ontology import Ontology
from vhin.trust import attach_memberships, attach_trust, domain_members, fingerprint
from vhin.workspace import Workspace


@pytest.fixture
def memory(tmp_path):
    return KnowledgeStore(Workspace(tmp_path/"state.db"))


def catalog(snapshot="s1", formula="SUM(amount)"):
    c=Ontology({"snapshot_id":snapshot,"tables":{}},[],metrics={})
    c._put("domain:f","domain","Finance","Finance",{})
    c._put("domain:r","domain","Reporting","Reporting",{})
    c._put("domain:o","domain","Operations","Operations",{})
    c._link("domain:f","domain:r","contains")
    c._put("dataset:sales","dataset","Sales","Revenue transactions",{"columns":[{"name":"amount","type":"DOUBLE"}]})
    c._put("dataset:other","dataset","Other sales","Revenue transactions",{})
    c._put("metric:revenue","metric","Revenue","Revenue definition",{"definition":{"expression":formula}})
    c._link("metric:revenue","dataset:sales","computed_from")
    c._link("domain:r","dataset:sales","contains")
    c._link("domain:o","dataset:other","contains")
    return c


def apply(memory,c):
    attach_memberships(c,memory.memberships())
    attach_trust(c,memory.trust_records())
    attach_pages(c,memory.pages(effective=True),lambda _:None)
    attach_snippets(c,memory.snippets(),lambda _:None,lambda *_:None,set())
    return c


def review(memory,c,ident,state):
    return memory.set_trust(c,ident,state,"Reviewed source",fingerprint(c,ident))


def test_trust_version_and_deprecation_excludes_dependents(memory):
    c=catalog()
    review(memory,c,"dataset:sales","certified")
    c=apply(memory,catalog())
    assert authority(c.nodes["dataset:sales"])==.95
    stale=apply(memory,catalog("s2"))
    assert stale.nodes["dataset:sales"]["trust"]["stale"]
    assert stale.nodes["dataset:sales"]["trust"]["state"]=="unreviewed"
    with pytest.raises(ValueError,match="version changed"):
        memory.set_trust(stale,"dataset:sales","certified","Review",fingerprint(c,"dataset:sales"))
    review(memory,c,"dataset:sales","deprecated")
    d=apply(memory,catalog("s2"))
    assert d.nodes["dataset:sales"]["trust"]["state"]=="deprecated"
    assert d.nodes["metric:revenue"]["context_excluded"]=="deprecated_dependency"
    for method in ["bm25","authority","hybrid"]:
        r=rank_context(d,"Revenue",method=method,dense=[("dataset:sales",1),("metric:revenue",1)])
        assert {x["id"] for x in r["results"]}.isdisjoint({"dataset:sales","metric:revenue"})
    assert len(memory.trust_records("dataset:sales"))==2
    review(memory,d,"dataset:sales","unreviewed")
    assert "context_excluded" not in apply(memory,catalog("s2")).nodes["metric:revenue"]


def test_membership_overrides_and_scoped_search(memory):
    c=catalog()
    assert "dataset:sales" in domain_members(c,"domain:f")
    memory.set_membership(c,"domain:r","dataset:sales",False)
    memory.set_membership(c,"domain:f","metric:revenue",True)
    c=apply(memory,catalog())
    assert domain_members(c,"domain:f")=={"domain:f","domain:r","metric:revenue"}
    for method in ["bm25","authority","hybrid"]:
        result=rank_context(c,"Revenue",domain_id="domain:f",method=method,dense=[("dataset:other",1)])
        assert [x["id"] for x in result["results"]]==["metric:revenue"]
    with pytest.raises(ValueError,match="Unknown domain"):
        rank_context(c,"Revenue",domain_id="domain:missing")


def publish(memory,c,**kwargs):
    p=memory.create_page(page_record(PageInput(domain_id="domain:f",**kwargs),c,lambda _:None))
    memory.transition(p["id"],1,"publish")
    return "page:"+p["id"]


def test_page_content_sources_and_navigation_are_distinct(memory):
    c=catalog()
    a=publish(memory,c,title="A",description="Reference",concept_key="a",body="Definition of recognized margin")
    c=apply(memory,catalog())
    b=publish(memory,c,title="B",description="Reference",concept_key="b",body="Cohort depreciation",source_asset_ids=["metric:revenue"],related_page_ids=[a])
    c=apply(memory,catalog())
    assert c.get(b)["body"]=="Cohort depreciation"
    assert rank_context(c,"Cohort depreciation",method="bm25",domain_id="domain:f")["results"][0]["id"]==b
    assert any(e["from"]==b and e["to"]==a and e["kind"]=="related_page" for e in c.relationships)
    assert any(e["from"]==b and e["to"]=="metric:revenue" and e["kind"]=="derived_from" for e in c.relationships)
    # Changing the source definition within the same snapshot invalidates B.
    assert b not in apply(memory,catalog(formula="AVG(amount)")).nodes
    assert a in apply(memory,catalog(formula="AVG(amount)")).nodes
    # Archiving related A does not invalidate B.
    old=memory.page_history(a[5:])[0]
    memory.transition(a[5:],old["revision"],"archive")
    assert b in apply(memory,catalog()).nodes
    review(memory,c,"dataset:sales","deprecated")
    assert b not in apply(memory,catalog()).nodes


def test_catalog_learning_certified_source_not_arbitrary_links(memory):
    c=catalog()
    review(memory,c,"dataset:other","certified")
    c=apply(memory,catalog())
    source=catalog_source(c,"metric:revenue")
    claim=SnippetClaim(title="Observed revenue",description="Uses SUM",concept_key="obs",quote="SUM(amount)",asset_ids=["dataset:other"])
    assert learn(memory,c,source,generate=lambda _:Claims(claims=[claim]),model="fixture")["status"]=="done"
    row=memory.snippets()[0]; ident="snippet:"+row["id"]
    assert row["state"]=="pending"
    assert ident not in apply(memory,catalog()).nodes
    memory.review_snippet(row["id"],"active")
    c=apply(memory,catalog())
    assert c.nodes[ident]["certified_source_ids"]==[]
    review(memory,c,"metric:revenue","certified")
    c=apply(memory,catalog())
    assert c.nodes[ident]["certified_source_ids"]==["metric:revenue"]
    assert authority(c.nodes[ident])==pytest.approx(.60)
    assert ident not in apply(memory,catalog(formula="AVG(amount)")).nodes


def test_usage_is_versioned_deduplicated_and_weighted(memory):
    c=catalog()
    result=rank_context(c,"Revenue",kind="dataset")
    asset="dataset:sales"
    for actor in ["session:s1","session:s1","session:s2","mcp","local"]:
        ident=memory.record_search(actor,"Revenue",result,c)
        memory.submit_feedback(ident,asset,"cited",actor=actor)
    assert memory.citation_usage(c)=={asset:2}
    assert memory.citation_usage(catalog("s2"))=={}
    weights=RankingWeights(**{k:100 if k=="usage" else 0 for k in RankingWeights.model_fields})
    r=rank_context(c,"Revenue",kind="dataset",profile=RankingProfile(weights=weights),usage=memory.citation_usage(c))
    assert r["results"][0]["id"]==asset
    assert r["results"][0]["score"]==pytest.approx(r["results"][0]["signals"]["usage"],abs=1e-6)
    # An existing saved profile must not acquire a new nonzero signal.
    old=RankingProfile().model_dump()
    del old["weights"]["usage"]
    with memory.workspace.db(True) as db:
        db.execute("INSERT INTO ontology_ranking VALUES(1,?)",(json.dumps(old),))
    assert memory.ranking_profile().weights.usage==0


def test_failed_learning_is_not_reported_as_reused(memory):
    c=catalog()
    source=catalog_source(c,"metric:revenue")
    def fail(_): raise RuntimeError("provider unavailable")
    with pytest.raises(ValueError,match="failed"):
        learn(memory,c,source,generate=fail,model="fixture")
    assert learn(memory,c,source,generate=fail,model="fixture")["status"]=="failed"
