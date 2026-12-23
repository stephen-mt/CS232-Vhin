from vhin.sessions import public_item
from vhin.mcp_server import scoped_results
from vhin.profiles import ProfileInput
import pytest

def test_no_private_reasoning_or_meta():
    assert public_item({"type":"reasoning","content":[{"text":"private"}]}) is None
    assert public_item({"type":"message","role":"assistant","is_meta":True,"content":[{"text":"private"}]}) is None
    assert public_item({"type":"message","role":"assistant","content":[{"type":"output_text","text":"public"}]})["text"]=="public"

def test_scope_filter():
    result={"results":[{"kind":"snippet","title":"visible","domains":["domains/finance"],"links":[]},
      {"kind":"snippet","title":"other domain","domains":["domains/hr"],"links":[]},
      {"kind":"snippet","title":"forbidden table","domains":["domains/finance"],"links":[{"asset_type":"ASSET_TYPE_UC_TABLE","asset_id":"acme.sales.refunds"}]}]}
    assert [x["title"] for x in scoped_results(result,{"domains":["domains/finance"],"datasets":["acme.sales.orders"]})["results"]]==["visible"]

def test_invalid_dataset_names():
    with pytest.raises(ValueError): ProfileInput(name="a",description="b",datasets=["../../private"])


def test_raw_pages_and_unknown_assets_not_authorized():
    p={"domains":["domains/finance"],"datasets":["acme.sales.orders"]}
    r={"kind":"page","state":"PUBLISHED","domains":p["domains"],"links":[]}
    assert not scoped_results({"results":[r]},p)["results"]
    assert scoped_results({"results":[{**r,"detail_verified":True}]},p)["results"]
    assert not scoped_results({"results":[{**r,"detail_verified":True,"data_mapping":{"asset_type":"ASSET_TYPE_UC_TABLE","asset_id":"acme.sales.customers"}}]},p)["results"]
    assert not scoped_results({"results":[{**r,"detail_verified":True,"links":[{"asset_type":"ASSET_TYPE_UC_SCHEMA","asset_id":"acme.sales"}]}]},p)["results"]

def test_public_results_reference_only_persisted_profile_artifact(tmp_path):
    from types import SimpleNamespace
    from vhin.store import write
    import json
    rid="a"*32
    result={"id":rid,"profile_id":"b"*32,"rows":[[42]]}
    write(tmp_path/"results"/(rid+".json"),result)
    event={"type":"function_call_output","output":json.dumps([{"type":"text","text":json.dumps(result)}])}
    assert public_item(event,SimpleNamespace(state=tmp_path),"b"*32)["result_id"]==rid
    assert public_item(event,SimpleNamespace(state=tmp_path),"c"*32)["result_id"] is None
    assert public_item(event)["result_id"] is None


def test_pdf_provenance_ambiguous_blocks_rejected():
    from types import SimpleNamespace
    from vhin.docling_worker import page_for_block
    assert page_for_block([SimpleNamespace(page_no=2),SimpleNamespace(page_no=2)])==2
    with pytest.raises(ValueError):page_for_block([])
    with pytest.raises(ValueError):page_for_block([SimpleNamespace(page_no=1),SimpleNamespace(page_no=2)])

def test_pie_requires_complete_grouped_data():
    from vhin.charts import chart,ChartRequest
    data={"id":"x","columns":["channel","count"],"rows":[["online",3],["store",2]],"truncated":False}
    spec=ChartRequest(result_id="x",kind="pie",x="channel",y="count")
    assert chart(data,spec)["values"]==[{"label":"online","value":3},{"label":"store","value":2}]
    with pytest.raises(ValueError):chart({**data,"truncated":True},spec)
    with pytest.raises(ValueError):chart({**data,"rows":[["online",3],["online",2]]},spec)


def test_local_model_endpoint_is_fixed_by_deployment():
    from vhin.config import local_model_url
    assert local_model_url("http://127.0.0.1:18090/v1")=="http://127.0.0.1:18090/v1"
    assert local_model_url("http://model:18090/v1",True)=="http://model:18090/v1"
    with pytest.raises(ValueError):local_model_url("http://model:18090/v1")
    with pytest.raises(ValueError):local_model_url("https://example.com/v1",True)


def test_chart_artifact_is_scoped_and_resolved(tmp_path):
    from types import SimpleNamespace
    from vhin.store import write,read
    from vhin.charts import create_artifact,ChartRequest
    cfg=SimpleNamespace(state=tmp_path)
    rid="a"*32
    pid="b"*32
    result={"id":rid,"profile_id":pid,"columns":["channel","n"],"rows":[["web",3],["store",2]],"truncated":False}
    write(tmp_path/"results"/(rid+".json"),result)
    request=ChartRequest(result_id=rid,kind="bar",x="channel",y="n")
    with pytest.raises(ValueError):create_artifact(cfg,"c"*32,request)
    artifact=create_artifact(cfg,pid,request)
    assert read(tmp_path/"charts",artifact["id"])==artifact
    assert artifact["values"]==[{"label":"web","value":3},{"label":"store","value":2}]
    event={"type":"function_call_output","output":{"chart_id":artifact["id"],"result_id":rid}}
    assert public_item(event,cfg,pid)["chart_id"]==artifact["id"]
    assert public_item(event,cfg,"c"*32)["chart_id"] is None
    assert public_item({**event,"output":{**event["output"],"result_id":"d"*32}},cfg,pid)["chart_id"] is None


def test_analytical_scope_with_pinned_omnigent(tmp_path):
    from dataclasses import fields, replace
    from omnigent.spec import load
    from omnigent.spec.types import ToolGroupsConfig
    from omnigent.tools.manager import ToolManager
    from vhin.agent_scope import analytical_tool_groups
    from vhin.config import Config
    from vhin.profiles import DEFAULT, DEFAULT_ID, render
    import json
    cfg=replace(Config.load(),state=tmp_path,harness="openai-agents",provider="vhin-local",model="qwen3-4b-instruct-2507")
    path=render(cfg,{"id":DEFAULT_ID,**DEFAULT.model_dump()})
    spec=load(path.parent)
    assert analytical_tool_groups()=={f.name:False for f in fields(ToolGroupsConfig)}
    assert not spec.spawn and not spec.async_enabled and not spec.timers
    assert all(not getattr(spec.tool_groups,f.name) for f in fields(ToolGroupsConfig))
    baseline=ToolManager(replace(spec,tool_groups=ToolGroupsConfig()),os_env_schema_only=True)
    scoped=ToolManager(spec,os_env_schema_only=True)
    assert len(scoped.get_tool_schemas())<len(baseline.get_tool_schemas())
    assert len(json.dumps(scoped.get_tool_schemas()))<len(json.dumps(baseline.get_tool_schemas()))//3
    names=set(scoped.get_tool_names())
    assert not any(n.startswith(("browser_","memory_","sys_space_","sys_os_","sys_scheduled_task_","sys_agent_")) for n in names)
    assert "sys_session_get_history" in names  # Native session functionality remains.
