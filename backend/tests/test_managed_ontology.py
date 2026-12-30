"""Independent lifecycle / context tests; fixture responses are not model accuracy."""
from types import SimpleNamespace
import pytest

from vhin.knowledge import KnowledgeStore, PageInput, page_record, attach_pages
from vhin.ontology import Ontology
from vhin.workspace import Workspace


@pytest.fixture
def memory(tmp_path):
    return KnowledgeStore(Workspace(tmp_path/"workspace.db"))


def catalog():
    c = Ontology({"snapshot_id":"s1","tables":{}}, [], metrics={})
    c._put("domain:finance","domain","Finance","Finance",{"source":"fixture"})
    c._put("concept:revenue","concept","Revenue","Revenue",{"source":"fixture"})
    return c


def page(c, description="Exclude cancelled sales"):
    return page_record(PageInput(domain_id="domain:finance", concept_key="revenue",
                                 title="Revenue", description=description,
                                 asset_ids=["concept:revenue"]),c,lambda _:None)


def test_page_lifecycle_draft_does_not_replace_published(memory):
    c = catalog()
    draft = memory.create_page(page(c))
    assert not memory.pages(effective=True)
    published = memory.transition(draft["id"],1,"publish")
    cert = memory.transition(draft["id"],published["revision"],"certify")
    memory.edit_page(draft["id"],cert["revision"],page(c,"Changed definition"))
    assert memory.pages(effective=True)[0]["description"] == "Exclude cancelled sales"
    attach_pages(c,memory.pages(effective=True),lambda _:None)
    assert c.get("page:"+draft["id"])["state"] == "certified"
    with pytest.raises(ValueError,match="revision"):
        memory.transition(draft["id"],cert["revision"],"archive")
    memory.transition(draft["id"],4,"archive")
    assert not memory.pages(effective=True)
    assert len(memory.page_history(draft["id"])) == 5


def test_snippet_dedup_and_source_invalidation(memory):
    from vhin.knowledge import SnippetClaim, snippet_record, document_source, attach_snippets
    c = catalog()
    c._put("document:d","document","Policy","Policy",{"source":"fixture"})
    ev = dict(id="e", document_id="d", sha256="sha", filename="policy.pdf",page_num=1,
              element_type="text",bbox=[0,0,1,1],raw_text="Exclude cancelled orders.")
    source = document_source(ev)
    claim = SnippetClaim(title="Revenue",description="Exclude cancelled orders.",concept_key="revenue",
                         quote="Exclude cancelled orders.",domain_id="domain:finance",asset_ids=["concept:revenue"])
    data = snippet_record(claim,source,c)
    first = memory.put_snippet(data)
    assert memory.put_snippet(data)["id"] == first["id"]
    assert len(memory.snippets()) == 1
    assert first["state"]=="pending"
    attach_snippets(c,memory.snippets(),lambda _:ev,lambda *_:None,{"d"})
    assert "snippet:"+first["id"] not in c.nodes
    memory.review_snippet(first["id"],"active")
    attach_snippets(c,memory.snippets(),lambda _:ev,lambda *_:None,{"d"})
    assert c.get("snippet:"+first["id"])["quote"] == claim.quote
    other = catalog()
    other._put("document:d","document","Policy","Policy",{"source":"fixture"})
    attach_snippets(other,memory.snippets(),lambda _:ev,lambda *_:None,set())
    assert "snippet:"+first["id"] not in other.nodes
    memory.review_snippet(first["id"],"rejected")
    assert memory.put_snippet(data)["state"] == "rejected"
    with pytest.raises(ValueError,match="exact"):
        snippet_record(claim.model_copy(update={"quote":"not there"}),source,c)


def test_learning_real_source_validation_and_idempotence(memory):
    from vhin.learning import Claims,learn
    from vhin.knowledge import SnippetClaim,sql_source
    c = catalog()
    receipt = {"id":"result-1","snapshot_id":"s1","sql":"SELECT SUM(amount) FROM sales WHERE status = 'completed'","tables":[]}
    source = sql_source("session-1",receipt)
    quote = "status = 'completed'"
    valid = SnippetClaim(title="Revenue",description="Observed completed orders filter",concept_key="revenue",quote=quote)
    invalid = valid.model_copy(update={"quote":"nonexistent"})
    calls=[]
    def generate(prompt):
        calls.append(prompt)
        return Claims(claims=[valid,invalid])
    result = learn(memory,c,source,generate=generate,model="fixture")
    assert (result["count"],result["rejected"]) == (1,1)
    assert learn(memory,c,source,generate=generate,model="fixture")["status"] == "reused"
    assert len(calls) == len(memory.snippets()) == 1
    assert memory.learning_runs()[0]["state"] == "done"


def test_authority_and_conflict_precedence(memory):
    from vhin.context_rank import rank_context, build_context_index, dense_context
    c=catalog()
    p=memory.create_page(page(c))
    memory.transition(p["id"],1,"publish")
    memory.transition(p["id"],2,"certify")
    attach_pages(c,memory.pages(effective=True),lambda _:None)
    c._put("snippet:s","snippet","Revenue cancelled sales","Revenue includes cancelled sales",{
        "source":"fixture","source_kind":"sql","concept_key":"revenue","domain_id":"domain:finance","state":"active"})
    result=rank_context(c,"revenue cancelled sales")
    ids=[r["id"] for r in result["results"]]
    assert ids.index("page:"+p["id"])<ids.index("snippet:s")
    assert result["possible_conflicts"][0]["preferred"]=="page:"+p["id"]
    assert build_context_index(memory,c,"fixture",lambda _: [1.,1.])["indexed"]==2
    dense=dense_context(memory,c,"revenue","fixture",lambda _: [1.,1.])
    assert rank_context(c,"revenue",method="hybrid",dense=dense)["ranker"]=="hybrid"


def test_feedback_scoped_and_separate_from_citation(memory):
    from vhin.context_rank import rank_context
    c=catalog()
    result=rank_context(c,"revenue")
    search=memory.record_search("session:a","revenue",result,c)
    with pytest.raises(ValueError,match="scope"):
        memory.submit_feedback(search,"concept:revenue","helpful",actor="session:b")
    with pytest.raises(ValueError,match="returned"):
        memory.submit_feedback(search,"not-returned","helpful",actor="session:a")
    memory.submit_feedback(search,"concept:revenue","helpful",actor="session:a")
    memory.submit_feedback(search,"concept:revenue","cited",actor="session:a")
    another=memory.record_search("session:a","revenue",result,c)
    memory.submit_feedback(another,"concept:revenue","helpful",actor="session:a")
    assert not memory.feedback_counts(c)  # agent self-votes do not affect rank
    human=memory.record_search("local","revenue",result,c)
    memory.submit_feedback(human,"concept:revenue","helpful",actor="local")
    assert memory.feedback_counts(c)["concept:revenue"]["helpful"]==1
    assert memory.usage()["assets"]["concept:revenue"]["cited"]==1


def test_manager_end_to_end_api(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from vhin import api_v2
    from vhin.documents import DocumentStore
    monkeypatch.setattr(api_v2,"state",Workspace(tmp_path/"sessions.db"))
    monkeypatch.setattr(api_v2,"store",DocumentStore(tmp_path/"documents.db"))
    async def warehouse(method,path,data=None,timeout=25):
        return {"snapshot_id":"custom","tables":{}}
    monkeypatch.setattr(api_v2,"warehouse",warehouse)
    with TestClient(api_v2.app) as client:
        domain=client.post("/api/ontology/domains",json={"title":"Finance"}).json()
        child=client.post("/api/ontology/domains",json={"title":"Revenue","parent_id":domain["id"]}).json()
        assert child["parent_id"]==domain["id"]
        draft=client.post("/api/ontology/pages",json={"title":"Net revenue","description":"Only completed orders count",
            "domain_id":child["id"],"concept_key":"revenue","asset_ids":[child["id"]]}).json()
        assert draft["state"]=="draft"
        ident=draft["id"]
        path="/api/ontology/pages/"+ident+"/transition"
        assert client.post(path,json={"revision":1,"action":"publish"}).json()["state"]=="published"
        assert client.post(path,json={"revision":2,"action":"certify"}).json()["state"]=="certified"
        context=client.post("/api/ontology/context-search",json={"query":"Net revenue","kind":"page"}).json()
        assert context["results"][0]["id"]=="page:"+ident
        assert client.post("/api/ontology/feedback",json={"search_id":context["search_id"],"asset_id":"page:"+ident,"rating":"helpful"}).status_code==200
        manager=client.get("/api/ontology/manager").json()
        assert manager["counts"]["pages"]==1 and manager["usage"]["searches"]==1
        assert len(client.get("/api/ontology/pages/"+ident+"/history").json())==3
        assert client.post("/api/ontology/learn",json={"source_kind":"sql","source_id":"unknown"}).status_code==400
