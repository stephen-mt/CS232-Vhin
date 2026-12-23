from vhin.sessions import public_item
from vhin.mcp_server import scoped_results
from vhin.profiles import ProfileInput
import pytest

def test_no_private_reasoning_or_meta():
    assert public_item({"type":"reasoning","content":[{"text":"private"}]}) is None
    assert public_item({"type":"message","role":"assistant","is_meta":True,"content":[{"text":"private"}]}) is None
    assert public_item({"type":"message","role":"assistant","content":[{"type":"output_text","text":"public"}]})["text"]=="public"

def test_scope_filter():
    result={"results":[{"title":"visible","domains":["domains/finance"],"links":[]},
      {"title":"other domain","domains":["domains/hr"],"links":[]},
      {"title":"forbidden table","domains":["domains/finance"],"links":[{"asset_type":"ASSET_TYPE_UC_TABLE","asset_id":"acme.sales.refunds"}]}]}
    assert [x["title"] for x in scoped_results(result,{"domains":["domains/finance"],"datasets":["acme.sales.orders"]})["results"]]==["visible"]

def test_invalid_dataset_names():
    with pytest.raises(ValueError): ProfileInput(name="a",description="b",datasets=["../../private"])
