"""Profile-scoped tools over the existing MCP SDK, not a custom agent loop."""
from __future__ import annotations
import argparse,sys
from pathlib import Path
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mcp.server.fastmcp import FastMCP
from vhin.config import Config
from vhin.store import read
from vhin.query import execute
from vhin.ontology import tables,tool

def scoped_results(result,profile):
    if not isinstance(result,dict): raise ValueError("Unexpected search result")
    allowed=set(profile["datasets"]); domains=set(profile["domains"])
    # Fail closed on snippets/pages outside the selected domain or data scope.
    visible=[]
    for r in result.get("results",[]):
        if domains and not domains.intersection(r.get("domains",[])): continue
        table_links={l.get("asset_id") for l in r.get("links",[]) if l.get("asset_type")=="ASSET_TYPE_UC_TABLE"}
        if not table_links<=allowed: continue
        visible.append(r)
    return {"results":visible,"partial":bool(result.get("partial")) or len(visible)!=len(result.get("results",[]))}

def make_server(cfg,profile):
    server=FastMCP("Vhin approved analytical tools")
    @server.tool()
    def run_sql(sql:str)->dict:
        """Execute a single read-only analytical SELECT using only approved datasets."""
        return execute(cfg,profile,sql)
    @server.tool()
    def list_datasets()->list[dict]:
        """List authorized tables and their columns."""
        return [t for t in tables(cfg) if t["id"] in profile["datasets"]]
    @server.tool()
    def describe_table(full_name:str)->dict:
        """Get the schema for one approved table."""
        if full_name not in profile["datasets"]: raise ValueError("Dataset not approved")
        return next(t for t in list_datasets() if t["id"]==full_name)
    @server.tool()
    async def ontology_search(search_query:str)->dict:
        """Search approved business domains for authoritative terms and source citations."""
        if not search_query.strip() or len(search_query)>200: raise ValueError("Use 1–200 characters")
        result=await tool(cfg,"ontology_search",{"search_query":search_query,"max_results":5})
        return scoped_results(result,profile)
    @server.tool()
    async def ontology_get_asset_info(asset_type:str,asset_id:str)->dict:
        """Read approved table details. Search returns source evidence for other asset types."""
        if asset_type!="table" or asset_id not in profile["datasets"]: raise ValueError("Only approved table assets can be looked up")
        return await tool(cfg,"ontology_get_asset_info",{"asset_type":asset_type,"asset_id":asset_id})
    return server

def main():
    p=argparse.ArgumentParser()
    for arg in ("profile","state","unity-root","retail-root","uc-url","token-file"):
        p.add_argument("--"+arg,required=True)
    a=p.parse_args();cfg=replace(Config.load(),state=Path(a.state),unity_root=Path(a.unity_root),
        retail_root=Path(a.retail_root),uc_url=a.uc_url,token_file=Path(a.token_file))
    profile=read(cfg.state/"agents",a.profile)
    make_server(cfg,profile).run(transport="stdio")

if __name__=="__main__": main()
