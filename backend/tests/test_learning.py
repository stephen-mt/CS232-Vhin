import pytest
from vhin.context import ContextStore, Scope
from vhin.learning import LearningSource, Candidate, Extraction, learn

@pytest.fixture
def store(tmp_path):
    s=ContextStore(tmp_path/"ontology.db")
    s.domain("retail","Retail")
    return s

def test_learning_is_grounded_idempotent_and_shared_after_review(store):
    src=LearningSource(kind="sql",domain_id="retail",assets=["sales"],source_ref="session:a/result:b",snapshot="v1",text="SELECT sum(net_amount) FROM sales WHERE status = 'completed'")
    def generate(source):
        assert source.text==src.text
        return Extraction(proposals=[Candidate(title="Observed completed sales computation",concept_key="revenue",body="The observed calculation sums net_amount for completed sales.",quote="sum(net_amount)")])
    result=learn(store,src,generate)
    item=result["items"][0];assert item["status"]=="draft"
    assert item["learning_source"]["quote"]=="sum(net_amount)"
    scope=Scope(domains=["retail"],datasets=["sales"])
    assert store.search("completed sales",scope)["results"]==[]
    other=src.model_copy(update={"source_ref":"session:other/result:other"})
    assert learn(store,other,lambda _: pytest.fail("Repeated source called provider"))["duplicate"]
    store.review(item["id"],"certify")
    assert store.search("completed sales",scope)["results"][0]["id"]==item["id"]
    assert store.search("completed sales",Scope(domains=["retail"],datasets=[]))["results"]==[]
    # New snapshot is a different source; identical normalized definition is skipped.
    revised=src.model_copy(update={"snapshot":"v2"})
    assert learn(store,revised,generate)["items"]==[]
    assert len(store.list_items())==1

def test_learner_rejects_unquoted_claim_atomically(store):
    src=LearningSource(kind="feedback",domain_id="retail",assets=[],source_ref="session:a/turn:b",text="Use the completed status")
    with pytest.raises(ValueError):
        learn(store,src,lambda _:Extraction(proposals=[Candidate(title="Fake",concept_key="fake",body="Fabricated policy",quote="not in source")]))
    assert not store.list_items()
    with store.connect() as db:assert not db.execute("SELECT * FROM learned_sources").fetchall()
