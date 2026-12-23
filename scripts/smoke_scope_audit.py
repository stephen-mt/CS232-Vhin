"""Live scope regression using actual UC pages, native search and Vhin MCP."""
import asyncio,json,os,sys,uuid
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from vhin.config import Config
from vhin.ontology import client
from smoke_vhin_api import call,main as smoke_m2

def payload(result):
    if result.structuredContent is not None:return result.structuredContent
    return json.loads(next(x.text for x in result.content if x.type=="text"))

async def run():
    cfg=Config.load()
    admin=client(cfg,True)
    marker="scopeaudit"+uuid.uuid4().hex[:10]
    pages=[]
    # Analyst can read both tables but the selected profile is orders-only.
    p=call("/agents",{"name":"Orders scope audit","description":"Synthetic profile",
        "domains":["domains/finance"],"datasets":["acme.sales.orders"]},201)
    assert p["active"],p
    session=call("/sessions",{"profile_id":p["id"],"title":"Dynamic registration audit"},201)
    assert call("/sessions/"+session["id"])["profile_id"]==p["id"]
    print("PASS: newly saved profile activated and opened without restarting Omnigent")
    call("/agents",{"name":"Bad domain","description":"Synthetic profile",
        "domains":["domains/not-real"],"datasets":["acme.sales.orders"]},400)
    for label,table in [("orders","acme.sales.orders"),("customers","acme.sales.customers")]:
        page=admin.create_page("domains/finance",marker+" "+label,body=marker+" "+label+" verified body",state="DRAFT")
        admin.create_page_asset_link(page["name"],"RELATED_ASSETS","ASSET_TYPE_UC_TABLE",table)
        admin.update_page(page["name"],{"state":"PUBLISHED"})
        pages.append(page)
    try:
        result=call("/knowledge/search?q="+marker+"&profile_id="+p["id"])
        assert [h["id"] for h in result["results"]]==[pages[0]["name"]],result
        assert result["results"][0]["body"].endswith("verified body") and result["partial"],result
        args=[str(Path(__file__).resolve().parents[1]/"backend/vhin/mcp_server.py"),
            "--profile",p["id"],"--state",str(cfg.state),"--unity-root",str(cfg.unity_root),
            "--retail-root",str(cfg.retail_root),"--uc-url",cfg.uc_url,"--token-file",str(cfg.token_file),
            "--catalog",cfg.catalog,"--upload-schema",cfg.upload_schema]
        async with stdio_client(StdioServerParameters(command=sys.executable,args=args)) as (r,w):
            async with ClientSession(r,w) as s:
                await s.initialize()
                hit=await s.call_tool("ontology_search",{"search_query":marker})
                assert not hit.isError,hit
                assert [h["id"] for h in payload(hit)["results"]]==[pages[0]["name"]],hit
                detail=await s.call_tool("ontology_get_asset_info",{"asset_type":"knowledge_page","asset_id":pages[0]["name"]})
                assert not detail.isError and payload(detail)["body"].endswith("verified body"),detail
                denied=await s.call_tool("ontology_get_asset_info",{"asset_type":"knowledge_page","asset_id":pages[1]["name"]})
                assert denied.isError,denied
                result=await s.call_tool("run_sql",{"sql":"SELECT count(*) AS n FROM acme.sales.orders"})
                assert not result.isError,result
                rid=payload(result)["id"]
                visual=await s.call_tool("create_chart",{"result_id":rid,"kind":"kpi","y":"n"})
                assert not visual.isError,visual
                artifact=call("/charts/"+payload(visual)["chart_id"])
                assert artifact["profile_id"]==p["id"] and artifact["values"]==[{"label":"n","value":5000}],artifact
                other=next(x for x in call("/agents") if x["name"]=="Retail analyst")
                foreign=call("/query",{"profile_id":other["id"],"sql":"SELECT count(*) AS n FROM acme.sales.orders"})
                denied_chart=await s.call_tool("create_chart",{"result_id":foreign["id"],"kind":"kpi","y":"n"})
                assert denied_chart.isError,denied_chart
                print("PASS: actual MCP SQL-to-chart artifact and cross-profile denial",flush=True)
                print("PASS: native page hydration, profile-filtered links, direct scoped MCP lookup and denial")
    finally:
        for page in pages:admin.delete_page(page["name"])

if __name__=="__main__":
    smoke_m2()
    asyncio.run(run())
