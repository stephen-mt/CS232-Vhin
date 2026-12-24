import hashlib
import json
import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from vhin.gateway import RequireClient, create_gateway


@pytest.mark.asyncio
async def test_real_scoped_mcp_clients(tmp_path,monkeypatch):
    a="analyst-"+"a"*40;b="steward-"+"b"*40
    monkeypatch.setenv("VHIN_MCP_CLIENTS_JSON",json.dumps({
        "a":{"token_sha256":hashlib.sha256(a.encode()).hexdigest(),"profile_id":"sales","write":False},
        "b":{"token_sha256":hashlib.sha256(b.encode()).hexdigest(),"profile_id":"finance","write":True},
    }))
    def profile(p):return {"domains":[p],"datasets":[p],"tools":["ontology_search","ontology_create_page","ontology_get_asset_info","ontology_list_domains"],"mode":"hybrid_text"}
    calls=[]
    async def internal(name,args):
        calls.append((name,args));return {"scope":args["scope"]}
    mcp=create_gateway(internal,profile)
    app=RequireClient(mcp.streamable_http_app())
    async with mcp.session_manager.run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://localhost:8000") as http:
            assert (await http.post("/")).status_code==401
        for token,domain in [(a,"sales"),(b,"finance")]:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),headers={"Authorization":"Bearer "+token}) as http:
                async with streamable_http_client("http://localhost:8000/",http_client=http) as (r,w,_):
                    async with ClientSession(r,w) as session:
                        await session.initialize()
                        result=await session.call_tool("ontology_search",{"query":"revenue","scope":{"domains":["private"]}})
                        assert not result.isError
                        assert calls[-1][1]["scope"]=={"domains":[domain],"datasets":[domain]}
                        result=await session.call_tool("ontology_create_page",{"domain_id":domain,"title":"Revenue","concept_key":"rev","body":"definition"})
                        assert result.isError==(domain=="sales")
