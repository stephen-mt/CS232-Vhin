import pytest
from google.genai import types
from vhin.agent import run_agent
from vhin.workspace import Workspace
from vhin.ingest_v2 import normalized_bbox,crop_bounds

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
