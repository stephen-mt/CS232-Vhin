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
