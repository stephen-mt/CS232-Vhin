"""Regression cases from the M7 audit; no live model inference is claimed."""
import json
import pytest
from pydantic import ValidationError
from vhin.context_rank import RankingProfile, RankingWeights, rank_context, graph_support, build_context_index, dense_context
from vhin.knowledge import KnowledgeStore, SnippetClaim, snippet_record, sql_source, document_source, attach_snippets, attach_pages, page_record, PageInput, available
from vhin.ontology import Ontology, KnowledgeInput, knowledge_record
from vhin.workspace import Workspace
from vhin.learning import learn, Claims


@pytest.fixture
def memory(tmp_path):
    return KnowledgeStore(Workspace(tmp_path/"w.db"))


def catalog():
    c=Ontology({"snapshot_id":"s1","tables":{}},[],metrics={})
    c._put("domain:f","domain","Finance","Finance",{"source":"test"})
    c._put("concept:revenue","concept","Revenue","Revenue",{"source":"test"})
    return c


def put_page(c,ident,title,description):
    c._put(ident,"page",title,description,{"source":"test","state":"certified","domain_id":"domain:f","concept_key":ident.split(":")[1]})


def profile(**weights):
    return RankingProfile(agent_ranker="hybrid",weights=RankingWeights(**({k:0 for k in RankingWeights.model_fields}|weights)))


def test_weights_change_order_and_explain_score(memory):
    c=catalog()
    put_page(c,"page:a","Revenue policy","Revenue policy")
    put_page(c,"page:b","Other rule","A different description")
    # B wins semantic; A wins lexical. This is a controlled vector fixture.
    dense=[("page:a",.4),("page:b",.91)]
    lexical=profile(lexical=100,semantic=0)
    semantic=profile(lexical=0,semantic=100)
    for settings,expected in ((lexical,"page:a"),(semantic,"page:b")):
        r=rank_context(c,"Revenue policy",kind="page",method="hybrid",dense=dense,profile=settings)
        assert r["results"][0]["id"]==expected
        assert sum(r["weights"].values())==pytest.approx(1)
        for result in r["results"]:
            assert sum(result["contributions"].values())==pytest.approx(result["score"],abs=3e-6)
    memory.save_ranking_profile(semantic)
    assert KnowledgeStore(memory.workspace).ranking_profile()==semantic
    for invalid in ({"lexical":-1},{"authority":float("nan")},{"graph":101}):
        with pytest.raises(ValidationError): RankingWeights(**invalid)
    with pytest.raises(ValidationError): RankingWeights(**{k:0 for k in RankingWeights.model_fields})


def test_weak_vectors_abstain_even_with_authority_only_weights():
    c=catalog()
    put_page(c,"page:a","Unrelated","Unrelated")
    r=rank_context(c,"tax law",method="hybrid",dense=[("page:a",.003)],profile=profile(authority=100))
    assert r["abstained"] and not r["results"]
    # Higher threshold is honored.
    assert rank_context(c,"tax law",method="hybrid",dense=[("page:a",.6)],profile=RankingProfile(min_cosine=.8))["abstained"]


def test_explicit_graph_edges_change_support_not_candidate_scope():
    c=catalog()
    put_page(c,"page:a","Revenue policy","Revenue")
    put_page(c,"page:b","Revenue policy","Revenue")
    put_page(c,"page:unrelated","Unrelated","Other")
    c._link("page:b","concept:revenue","context_for")
    c._link("page:a","domain:f","contains")
    c._link("page:unrelated","concept:revenue","context_for")
    r=rank_context(c,"Revenue policy",kind="page",profile=profile(graph=100))
    assert r["results"][0]["id"]=="page:b"
    assert "page:unrelated" not in [x["id"] for x in r["results"]]
    assert r["results"][0]["signals"]["graph"]>0


def test_exact_id_and_precedence_not_score_inflation():
    c=catalog()
    c._put("dataset:xyz_123","dataset","Commerce orders","Historic transactions",{"source":"test"})
    assert rank_context(c,"xyz_123")["results"][0]["id"]=="dataset:xyz_123"
    put_page(c,"page:x","Canonical","Approved definition")
    c._put("snippet:bad","snippet","Tax policy","Observation",{"source":"test","source_kind":"sql","state":"active","domain_id":"domain:f","concept_key":"x"})
    r=rank_context(c,"tax policy",profile=profile(lexical=100))
    assert [x["id"] for x in r["results"]][:2]==["page:x","snippet:bad"]
    assert r["results"][0]["score"]<r["results"][1]["score"] # policy order, not fabricated score
    assert r["possible_conflicts"][0]["preferred"]=="page:x"


def test_sql_provenance_dedup_and_reused_learning(memory):
    c=catalog(); calls=[]
    claim=SnippetClaim(title="Calculation",description="Observed sum",concept_key="revenue",quote="SUM(amount)",domain_id="domain:f")
    receipts={}
    for i in range(3):
        r={"id":f"r{i}","snapshot_id":"s1","sql":"SELECT SUM(amount) FROM sales","tables":[]}
        receipts[(f"s{i}",r["id"])]=r
        out=learn(memory,c,sql_source(f"s{i}",r),generate=lambda _:calls.append(1) or Claims(claims=[claim]),model="test")
    assert len(calls)==1 and len(memory.snippets())==1
    row=memory.snippets()[0]
    assert row["state"]=="pending"
    assert len(memory.sql_origins()[row["source_digest"]])==3
    memory.review_snippet(row["id"],"active")
    del receipts[("s0","r0")]
    attach_snippets(c,memory.snippets(),lambda _:None,lambda s,r:receipts[(s,r)],set(),memory.sql_origins())
    assert c.get("snippet:"+row["id"])["source_id"] in ("r1","r2")


def test_false_claim_is_pending_even_if_quote_valid(memory):
    c=catalog()
    c._put("document:d","document","Policy","Policy",{"source":"test"})
    ev=dict(id="e",document_id="d",sha256="sha",filename="policy.pdf",page_num=1,element_type="text",bbox=[0,0,1,1],raw_text="Exclude cancelled orders.")
    claim=SnippetClaim(title="Revenue",description="Include cancelled orders.",concept_key="revenue",quote=ev["raw_text"],domain_id="domain:f")
    result=learn(memory,c,document_source(ev),generate=lambda _:Claims(claims=[claim]),model="test")
    assert result["count"]==1 and memory.pending_count()==1
    attach_snippets(c,memory.snippets(),lambda _:ev,lambda *_:None,{"d"})
    assert not any(n["kind"]=="snippet" for n in c.nodes.values())


def test_page_default_scope_rejects_inactive_document(memory):
    c=catalog()
    c._put("document:d","document","Policy","Policy",{"source":"test"})
    ev=dict(id="e",document_id="d",sha256="sha",filename="policy.pdf",page_num=1,element_type="text",bbox=[0,0,1,1],raw_text="Policy")
    data=page_record(PageInput(title="Policy",description="Policy",domain_id="domain:f",concept_key="policy",evidence_ids=["e"]),c,lambda _:ev)
    p=memory.create_page(data);memory.transition(p["id"],1,"publish")
    assert not available(memory.pages(effective=True)[0],c,lambda _:ev,set())
    attach_pages(c,memory.pages(effective=True),lambda _:ev,set())
    assert "page:"+p["id"] not in c.nodes
    attach_pages(c,memory.pages(effective=True),lambda _:ev,{"d"})
    assert "page:"+p["id"] in c.nodes


def test_legacy_migration_retains_duplicate_and_quarantines_active(tmp_path):
    w=Workspace(tmp_path/"legacy.db")
    with w.db(True) as db:
        db.execute("CREATE TABLE ontology_snippets(id TEXT PRIMARY KEY,source_key TEXT NOT NULL,data TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL)")
        c=catalog()
        for i in range(2):
            source=sql_source("s",{"id":str(i),"snapshot_id":"s1","sql":"SELECT SUM(amount) FROM sales","tables":[]})
            claim=SnippetClaim(title="Revenue",description="Observed sum",concept_key="revenue",quote="SUM(amount)")
            d=snippet_record(claim,source,c)
            db.execute("INSERT INTO ontology_snippets VALUES(?,?,?,?,?)",(str(i),"sql:"+str(i),json.dumps(d),"active","2025-01-01"))
    mem=KnowledgeStore(w)
    rows=mem.snippets()
    assert sorted(r["state"] for r in rows)==["pending","superseded"]
    assert not mem.snippets(active_only=True)
    with pytest.raises(KeyError): mem.review_snippet("1","active")
    mem.review_snippet("0","active")
    assert len(KnowledgeStore(w).snippets(active_only=True))==1


def test_catalog_over_1000_and_pagination():
    c=catalog()
    for i in range(1250): c._put(f"snippet:{i}","snippet",f"Observation {i}","Source observation",{"source":"test","source_kind":"sql","state":"active"})
    assert len(c.lookup(kind="snippet",offset=1200,limit=100)["results"])==50
    assert rank_context(c,"Observation",kind="snippet",offset=1200,limit=100)["total"]==1250


@pytest.mark.asyncio
async def test_agent_auto_hybrid_uses_persisted_profile_and_visible_fallback(memory,monkeypatch):
    from vhin import api_v2
    c=catalog();put_page(c,"page:x","Revenue policy","Revenue")
    monkeypatch.setattr(api_v2,"embedding_model",lambda:"fixture")
    monkeypatch.setattr(api_v2,"embed",lambda text,query=False:[1.,0.])
    p=RankingProfile(weights=RankingWeights(semantic=1,lexical=0))
    before=await api_v2.retrieve_context(c,memory,"Revenue",None,10,0,"auto",p)
    assert before["ranker"]=="authority" and before["warning"]
    build_context_index(memory,c,"fixture",lambda _:[1.,0.])
    after=await api_v2.retrieve_context(c,memory,"Revenue",None,10,0,"auto",p)
    assert after["ranker"]=="hybrid" and not after.get("warning")
    assert after["results"][0]["id"]=="page:x"


def test_data_agent_uses_hybrid_context_and_records_real_citation(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from vhin import api_v2
    from vhin.documents import DocumentStore
    monkeypatch.setattr(api_v2,"state",Workspace(tmp_path/"sessions.db"))
    monkeypatch.setattr(api_v2,"store",DocumentStore(tmp_path/"documents.db"))
    async def warehouse(method,path,data=None,timeout=25): return {"snapshot_id":"s1","tables":{}}
    monkeypatch.setattr(api_v2,"warehouse",warehouse)
    monkeypatch.setattr(api_v2,"model_config",lambda:{"chat":True,"embedding":True,"vision":False})
    monkeypatch.setattr(api_v2,"embedding_model",lambda:"fixture")
    monkeypatch.setattr(api_v2,"embed",lambda text,query=False:[1.,0.])
    observed={}
    async def agent(profile,history,question,dispatch,emit,artifacts=None):
        observed["hints"]=profile["context_candidates"]
        found=await dispatch("ontology_search",{"query":"Revenue policy","kind":"page"})
        assert found["ranker"]=="hybrid"
        asset=await dispatch("ontology_get_asset",{"asset_id":found["results"][0]["id"]})
        return await dispatch("finish_analysis",{"answer":"Reviewed policy.","ontology_ids":[asset["id"]]})
    monkeypatch.setattr(api_v2,"run_agent",agent)
    with TestClient(api_v2.app) as client:
        d=client.post("/api/ontology/domains",json={"title":"Finance"}).json()
        p=client.post("/api/ontology/pages",json={"title":"Revenue policy","description":"Completed orders","domain_id":d["id"],"concept_key":"revenue","asset_ids":[d["id"]]}).json()
        assert client.post("/api/ontology/pages/"+p["id"]+"/transition",json={"revision":1,"action":"publish"}).status_code==200
        assert client.post("/api/ontology/context-index").status_code==200
        config=client.get("/api/ontology/ranking").json()
        config["weights"]["semantic"]=2
        assert client.put("/api/ontology/ranking",json=config).status_code==200
        assert client.get("/api/ontology/ranking").json()["weights"]["semantic"]==2
        sid=client.post("/api/sessions",json={}).json()["id"]
        r=client.post(f"/api/sessions/{sid}/messages",json={"question":"Revenue policy"})
        assert r.status_code==200 and "event: final" in r.text, r.text
        assert observed["hints"]==[{"id":"page:"+p["id"],"kind":"page"}]
        turn=client.get(f"/api/sessions/{sid}").json()["turns"][0]
        assert turn["ontology_ids"]==["page:"+p["id"]]
        assert any(t["type"]=="context_retrieval" and t["ranker"]=="hybrid" for t in turn["trace"])


def test_legacy_knowledge_link_restored_after_page_attachment(memory):
    c=catalog()
    p=memory.create_page(page_record(PageInput(title="Revenue",description="Approved policy",domain_id="domain:f",concept_key="revenue",asset_ids=["concept:revenue"]),c,lambda _:None))
    memory.transition(p["id"],1,"publish")
    attach_pages(c,memory.pages(effective=True),lambda _:None)
    # Old M7 persisted these links even though their load order dropped them.
    legacy=memory.workspace.save_knowledge({"title":"Legacy","description":"Policy reference","asset_ids":["page:"+p["id"]],"aliases":[],"evidence_links":[],"bound_snapshot":"s1"})
    c.attach_knowledge(memory.workspace.knowledge(),lambda _:None)
    assert c.get("knowledge:"+legacy["id"])["title"]=="Legacy"
    # New cross-layer references are rejected instead of risking dependency cycles.
    with pytest.raises(ValueError):
        knowledge_record(KnowledgeInput(title="Circular",description="Invalid link",asset_ids=["page:"+p["id"]]),c,lambda _:None)
