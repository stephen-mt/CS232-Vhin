"""Scoped analytical tools built on the official MCP SDK, not an agent loop."""
from __future__ import annotations
import argparse
import sys
from pathlib import Path
from typing import Literal
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mcp.server.fastmcp import FastMCP
from vhin.config import Config
from vhin.store import read
from vhin.query import execute
from vhin.charts import ChartRequest, create_artifact
from vhin.ontology import tables,tool
from vhin.knowledge import search, page_detail, effective_scope, scoped_results


def make_server(cfg,profile):
    server=FastMCP("Vhin approved analytical tools")

    @server.tool()
    def run_sql(sql:str)->dict:
        """Execute a single read-only analytical SELECT using only approved datasets."""
        return execute(cfg,profile,sql)

    @server.tool()
    def create_chart(result_id:str,kind:Literal["bar","line","pie","donut","scatter","kpi"],y:str,x:str|None=None)->dict:
        """Create an inspectable chart from a previously executed result. Choose real column names; aggregate in SQL when needed. For KPI omit X."""
        artifact=create_artifact(cfg,profile["id"],ChartRequest(result_id=result_id,kind=kind,x=x,y=y))
        return {"chart_id":artifact["id"],"result_id":artifact["result_id"],"kind":kind,"x":x,"y":y}

    @server.tool()
    def list_datasets()->list[dict]:
        """List authorized tables and their actual schemas."""
        return [t for t in tables(cfg) if t["id"] in profile["datasets"]]

    @server.tool()
    def describe_table(full_name:str)->dict:
        """Get the schema for one approved and currently readable table."""
        match=next((t for t in list_datasets() if t["id"]==full_name),None)
        if not match:raise ValueError("Dataset is not approved or readable")
        return match

    @server.tool()
    async def ontology_search(search_query:str)->dict:
        """Search native Unity ontology for authoritative, scoped knowledge and source citations."""
        return await search(cfg,search_query,profile)

    @server.tool()
    async def ontology_get_asset_info(asset_type:str,asset_id:str)->dict:
        """Read approved table details or a published knowledge page in the selected scope."""
        scope=await effective_scope(cfg,profile)
        if asset_type=="knowledge_page":
            return await page_detail(cfg,scope,asset_id)
        if asset_type!="table" or asset_id not in scope["datasets"]:
            raise ValueError("Asset is not approved or readable")
        return await tool(cfg,"ontology_get_asset_info",{"asset_type":"table","asset_id":asset_id})
    return server


def main():
    p=argparse.ArgumentParser()
    for arg in ("profile","state","unity-root","retail-root","uc-url","token-file","catalog","upload-schema"):
        p.add_argument("--"+arg,required=True)
    a=p.parse_args()
    cfg=replace(Config.load(),state=Path(a.state),unity_root=Path(a.unity_root),
        retail_root=Path(a.retail_root),uc_url=a.uc_url,token_file=Path(a.token_file),
        catalog=a.catalog,upload_schema=a.upload_schema,admin_token_file=None)
    profile=read(cfg.state/"agents",a.profile)
    make_server(cfg,profile).run(transport="stdio")


if __name__=="__main__": main()
