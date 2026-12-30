import pytest
from google.genai import types
from vhin.agent import run_agent
from vhin.workspace import Workspace
from vhin.ingest_v2 import normalized_bbox,crop_bounds


def model_calls(*calls):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(id=str(i),name=name,args=args))
                             for i,(name,args) in enumerate(calls)]))])


@pytest.mark.asyncio
async def test_independent_asset_reads_overlap_and_reuse_successful_lookups():
    import asyncio

    together = asyncio.Event()
    dispatched = []
    responses = iter([
        model_calls(("ontology_get_asset",{"asset_id":"dataset:events"}),
                    ("ontology_get_asset",{"asset_id":"dataset:accounts"}),
                    ("ontology_get_asset",{"asset_id":"dataset:events"})),
        model_calls(("ontology_get_asset",{"asset_id":"dataset:accounts"})),
        model_calls(("finish_analysis",{"answer":"Compared the datasets."})),
    ])
    receipts = []

    async def dispatch(name,args):
        if name == "finish_analysis":
            return args
        dispatched.append(args["asset_id"])
        if len(dispatched) == 2:
            together.set()
        await asyncio.wait_for(together.wait(), timeout=1)
        return {"id":args["asset_id"]}

    async def generate(**kwargs):
        parts = kwargs["contents"][-1].parts
        if len(parts) == 3:
            assert [p.function_response.id for p in parts] == ["0","1","2"]
            assert parts[2].function_response.response["result"]["cached"]
        return next(responses)

    async def emit(kind,data):
        if kind == "tool_result":
            receipts.append(data)

    await run_agent({"tools":["ontology_get_asset"]},[], "Compare metadata",dispatch,emit,generate)
    assert sorted(dispatched) == ["dataset:accounts","dataset:events"]
    assert sum(bool(r.get("outcome",{}).get("cached")) for r in receipts) == 2


@pytest.mark.asyncio
async def test_last_work_round_leaves_finalization_and_reference_repair():
    responses = iter([
        model_calls(("execute_sql",{"sql":"SELECT COUNT(*) FROM accounts"})),
        model_calls(("finish_analysis",{"answer":"Draft","evidence_ids":["query-1"]})),
        model_calls(("finish_analysis",{"answer":"Done","result_id":"query-1"})),
    ])
    configs = []
    async def generate(**kwargs):
        configs.append(kwargs["config"])
        return next(responses)
    async def dispatch(name,args):
        if name == "execute_sql":
            return {"id":"query-1","rows":[[7]]}
        if args.get("evidence_ids"):
            raise ValueError("Use result_id for a query result")
        return args
    async def emit(*args):pass

    output = await run_agent({"tools":["execute_sql"]},[],"Count accounts",dispatch,emit,generate,max_steps=1)
    assert output == {"answer":"Done","result_id":"query-1"}
    assert configs[0].tool_config is None
    assert all(c.tool_config.function_calling_config.allowed_function_names == ["finish_analysis"] for c in configs[1:])


@pytest.mark.asyncio
@pytest.mark.parametrize("code,expected",[(429,"rate_limit"),(403,"provider_error"),(503,"provider_error")])
async def test_provider_errors_keep_safe_status_and_hide_payload(code, expected):
    from google.genai.errors import APIError
    from vhin.agent import AgentFailure

    async def generate(**kwargs):
        raise APIError(code,{"error":{"message":"private provider payload"}})
    async def unused(*args):pass
    with pytest.raises(AgentFailure) as exc:
        await run_agent({"tools":[]},[],"Question",unused,unused,generate)
    assert exc.value.kind == expected and exc.value.provider_status == code
    assert "private provider payload" not in str(exc.value)


@pytest.mark.asyncio
async def test_transient_finalization_retry_does_not_reexecute_tools():
    from google.genai.errors import APIError

    calls = []
    requested = []
    async def generate(**kwargs):
        requested.append(kwargs["config"])
        if len(requested) == 1:
            return model_calls(("execute_metric",{"metric_id":"active_accounts"}))
        if len(requested) == 2:
            raise APIError(503,{"error":{"message":"provider unavailable"}})
        return model_calls(("finish_analysis",{"answer":"Determined the total.","result_id":"r1"}))
    async def dispatch(name,args):
        calls.append(name)
        return {"id":"r1"} if name=="execute_metric" else args
    async def emit(*args):pass
    result = await run_agent({"tools":["execute_metric"]},[],"Active accounts",dispatch,emit,generate,max_steps=1)
    assert calls == ["execute_metric","finish_analysis"]
    assert result["result_id"] == "r1"
    assert requested[1] is requested[2]


@pytest.mark.asyncio
async def test_reserved_rounds_never_execute_a_new_query():
    from vhin.agent import AgentFailure

    calls = []
    async def generate(**kwargs):
        return model_calls(("execute_sql",{"sql":"SELECT COUNT(*) FROM accounts"}))
    async def dispatch(name,args):
        calls.append(name)
        return {"id":"r1"}
    async def emit(*args):pass

    with pytest.raises(AgentFailure) as exc:
        await run_agent({"tools":["execute_sql"]},[],"Count accounts",dispatch,emit,generate,max_steps=1)
    assert exc.value.kind == "iteration_budget"
    assert calls == ["execute_sql"]

@pytest.mark.asyncio
async def test_function_loop():
    # SDK-shaped test double, not a model/API integration claim.
    calls=[]
    def response(name,args):
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",parts=[types.Part(function_call=types.FunctionCall(name=name,args=args))]))])
    sequence=iter([response("search_documents",{"query":"revenue"}),response("execute_metric",{"metric_id":"net_revenue"}),response("finish_analysis",{"answer":"Result","result_id":"r","evidence_ids":["k"]})])
    async def generate(**kwargs):
        if calls:assert kwargs["contents"][-1].parts[0].function_response is not None
        return next(sequence)
    async def dispatch(name,args):
        calls.append(name)
        return {"answer":args["answer"]} if name=="finish_analysis" else {"id":"k" if name=="search_documents" else "r"}
    async def emit(*args):pass
    p={"instructions":"","datasets":["sales"],"tools":["search_documents","execute_metric"]}
    assert await run_agent(p,[],"Revenue?",dispatch,emit,generate)=={"answer":"Result"}
    assert calls==["search_documents","execute_metric","finish_analysis"]

def test_session_scope(tmp_path):
    w=Workspace(tmp_path/"session.db");a=w.new_session({});b=w.new_session({})
    r=w.save_result(a["id"],{"rows":[[1]]})
    with pytest.raises(KeyError):w.result(b["id"],r["id"])
    t=w.start(a["id"],"x")
    with pytest.raises(ValueError):w.start(a["id"],"y")
    w.finish(t,"done",{"answer":"ok"})
    assert w.session(a["id"])["turns"][0]["answer"]=="ok"

def test_delete_session_only_removes_its_turns_and_results(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from vhin import api_v2

    workspace = Workspace(tmp_path / "sessions.db")
    monkeypatch.setattr(api_v2, "state", workspace)
    old = workspace.new_session({})["id"]
    other = workspace.new_session({})["id"]
    old_result = workspace.save_result(old, {"rows": [[1]]})
    other_result = workspace.save_result(other, {"rows": [[2]]})
    turn = workspace.start(old, "Count events")

    with TestClient(api_v2.app) as client:
        assert client.delete(f"/api/sessions/{old}").status_code == 409
        assert workspace.result(old, old_result["id"]) == old_result
        workspace.finish(turn, "done", {"result_id": old_result["id"]})
        assert client.delete(f"/api/sessions/{old}").json() == {"deleted": True}
        assert client.get(f"/api/sessions/{old}").status_code == 404
        assert client.get(f"/api/sessions/{old}/results/{old_result['id']}").status_code == 404
        assert client.delete(f"/api/sessions/{old}").status_code == 404
        assert [s["id"] for s in client.get("/api/sessions").json()] == [other]
        assert workspace.result(other, other_result["id"]) == other_result
    with workspace.db() as db:
        assert db.execute("SELECT 1 FROM turns WHERE id=?", (turn,)).fetchone() is None
    with pytest.raises(KeyError):
        workspace.save_result(old, {"rows": [[3]]})
    with pytest.raises(KeyError):
        workspace.start(old, "Late turn")


def test_bbox():
    assert normalized_bbox((10,80,90,20),100,100,"BOTTOMLEFT")==pytest.approx([.1,.2,.9,.8])
    assert normalized_bbox((10,20,90,80),100,100,"TOPLEFT")==pytest.approx([.1,.2,.9,.8])
    assert crop_bounds([0,0,1,1],100,100)==(0,0,100,100)
    with pytest.raises(ValueError):normalized_bbox((10,20,10,80),100,100,"TOPLEFT")


@pytest.mark.asyncio
async def test_visual_tool_uses_real_function_response_part():
    from vhin.agent import VisualToolResult
    from PIL import Image
    import io
    buf=io.BytesIO();Image.new("RGB",(16,16),"green").save(buf,format="PNG");image=buf.getvalue()
    def response(name,args):
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",
            parts=[types.Part(function_call=types.FunctionCall(name=name,args=args))]))])
    count=0
    async def generate(**kwargs):
        nonlocal count
        count+=1
        if count==1:
            assert "inspect_visual_evidence" in {t.name for t in kwargs["config"].tools[0].function_declarations}
            return response("inspect_visual_evidence",{"evidence_id":"e","kind":"page"})
        tool=kwargs["contents"][-1].parts[0].function_response
        assert tool.parts[0].inline_data.data==image
        assert tool.parts[0].inline_data.mime_type=="image/png"
        assert tool.response=={"result":{"evidence_id":"e"}}
        return response("finish_analysis",{"answer":"Observed"})
    async def dispatch(name,args):
        return VisualToolResult({"evidence_id":"e"},image,"image/png") if name=="inspect_visual_evidence" else {"answer":args["answer"]}
    async def emit(*args): pass
    p={"instructions":"","datasets":[],"tools":["inspect_visual_evidence"]}
    assert await run_agent(p,[],"Inspect",dispatch,emit,generate)=={"answer":"Observed"}


@pytest.mark.asyncio
async def test_tool_using_agent_must_finalize_with_structured_citations():
    def response(part):
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",parts=[part]))])
    def call(name,args):
        return response(types.Part(function_call=types.FunctionCall(name=name,args=args)))
    sequence=iter([call("search_documents",{"query":"returns","top_k":8}),
                   response(types.Part(text="I found a return policy.")),
                   call("finish_analysis",{"answer":"Return policy","evidence_ids":["source"]})])
    dispatches=[]
    async def generate(**kwargs):
        if len(dispatches)==1 and len(kwargs["contents"])>3:
            assert "finish_analysis alone" in kwargs["contents"][-1].parts[0].text
        return next(sequence)
    async def dispatch(name,args):
        dispatches.append((name,args))
        return {"answer":args["answer"],"evidence_ids":args["evidence_ids"]} if name=="finish_analysis" else {"results":[{"id":"source"}]}
    async def emit(*args):pass
    result=await run_agent({"tools":["search_documents"]},[],"Return policy?",dispatch,emit,generate)
    assert result["evidence_ids"]==["source"]
    assert dispatches==[("search_documents",{"query":"returns","top_k":8}),("finish_analysis",{"answer":"Return policy","evidence_ids":["source"]})]


@pytest.mark.asyncio
async def test_plain_clarification_is_unverified():
    async def generate(**kwargs):
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",parts=[types.Part(text="Which document?")]))])
    async def dispatch(name,args):
        assert name=="finish_analysis" and args["unstructured"] is True
        return args
    async def emit(*args):pass
    assert (await run_agent({"tools":[]},[],"What was it?",dispatch,emit,generate))["answer"]=="Which document?"



def test_tool_context_pagination_never_skips_trimmed_items():
    from vhin.agent import compact
    items=[{"id":str(i),"description":"x"*240} for i in range(12)]
    page=compact({"results":items[:10],"total":len(items),"offset":0,"next_offset":10},limit=850)
    assert page["context_limited"] and 0<len(page["results"])<10
    assert page["next_offset"]==len(page["results"])
    assert compact({"results":items[10:],"total":12,"offset":10},limit=2000)["next_offset"] is None
    assert "error" in compact({"results":items[:1],"total":12,"offset":0},limit=80)


def test_restart_preserves_running_turn_receipts(tmp_path):
    path=tmp_path/"session.db";w=Workspace(path)
    s=w.new_session({})["id"];t=w.start(s,"Extract PDF")
    w.checkpoint(t,{"processing_jobs":[{"id":"job1","status":"queued"}]})
    current=Workspace(path).session(s)["turns"][0]
    assert current["status"]=="failed"
    assert current["processing_jobs"][0]["id"]=="job1"


@pytest.mark.asyncio
async def test_public_execution_events_are_real_and_do_not_expose_thought_or_draft():
    from vhin.agent import public_outcome
    def response(name,args):
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",parts=[
            types.Part(text="PRIVATE THOUGHT",thought=True),
            types.Part(function_call=types.FunctionCall(name=name,args=args))]))])
    sequence=iter([response("execute_sql",{"sql":"SELECT z FROM sales"}),
                   response("execute_sql",{"sql":"SELECT 1 FROM sales"}),
                   response("finish_analysis",{"answer":"Validated answer","result_id":"r1"})])
    async def generate(**kwargs):return next(sequence)
    async def dispatch(name,args):
        if name=="finish_analysis":return {"answer":args["answer"]}
        if " z " in args["sql"]:raise ValueError("Unknown column")
        return {"id":"r1","row_count":1,"rows":[["not public in activity"]]}
    events=[]
    async def emit(kind,data):events.append((kind,data))
    result=await run_agent({"tools":["execute_sql"]},[],"count",dispatch,emit,generate)
    assert result["answer"]=="Validated answer"
    assert "PRIVATE THOUGHT" not in repr(events)
    assert "Validated answer" not in repr(events)
    assert "not public in activity" not in repr(events)
    starts=[v for k,v in events if k=="tool"]
    receipts=[v for k,v in events if k=="tool_result"]
    assert [v["call_id"] for v in starts]==[v["call_id"] for v in receipts]
    assert [v["ok"] for v in receipts]==[False,True,True]
    assert receipts[0]["outcome"]["error"]=="Unknown column"
    assert receipts[1]["outcome"]["row_count"]==1
    assert len([k for k,_ in events if k=="model_request"])==3
    assert all(v["elapsed_ms"]>=0 for k,v in events if k=="model_response")
    assert public_outcome("inspect_document_evidence", {
        "filename":"Guide.pdf", "page_num":4, "content":"Document text",
    }) == {"filename":"Guide.pdf", "page_num":4}
    assert public_outcome("inspect_volume_page", {
        "name":"Guide.pdf", "page":4, "sha256":"internal digest",
    }) == {"filename":"Guide.pdf", "page":4}
