"""Local stdio MCP adapter over Vhin's ontology API.

Run via uv run --extra mcp python scripts/ontology_mcp.py.
This is not a network authentication boundary. Only loopback Vhin is supported.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse, quote
import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Vhin Ontology")


def call(method, path, data=None):
    base=os.getenv("VHIN_ONTOLOGY_API","http://127.0.0.1:8000").rstrip("/")
    url=urlparse(base)
    if url.scheme!="http" or url.hostname not in ("localhost","127.0.0.1","::1") or url.path or url.username or url.password:
        raise ValueError("Only a local Vhin HTTP API is supported")
    with httpx.Client(timeout=30,trust_env=False) as client:
        r=client.request(method,base+"/api/ontology"+path,json=data)
        r.raise_for_status()
        return r.json()


@mcp.tool()
def ontology_search(query:str, kind:str|None=None, ranker:str="auto", limit:int=10, offset:int=0, profile:dict|None=None, domain_id:str|None=None)->dict:
    """Search modeled and learned context, with possible conflicts and source IDs."""
    return call("POST","/context-search",{"query":query,"kind":kind,"ranker":ranker,"limit":limit,"offset":offset,"profile":profile,"actor":"mcp","domain_id":domain_id})


@mcp.tool()
def ontology_get_asset_info(asset_id:str)->dict:
    """Read the complete definition, source links and relationships of an asset."""
    return call("GET","/assets/"+quote(asset_id,safe=""))


@mcp.tool()
def ontology_read_snippet_source(asset_id:str)->dict:
    """Read the live source behind a known snippet: literal evidence or SQL, never query rows."""
    if not asset_id.startswith("snippet:"):
        raise ValueError("Provide a snippet asset ID")
    return call("GET","/snippets/"+quote(asset_id.split(":",1)[1],safe="")+"/source")


@mcp.tool()
def ontology_list_domains()->list:
    """List domains and subdomains accessible in the local workspace."""
    return call("GET","/domains")


# Write-capable tools are registered only when the local operator opts in.
if os.getenv("VHIN_MCP_ALLOW_WRITE","off")=="on":
    @mcp.tool()
    def ontology_create_page(title:str, description:str, concept_key:str, domain_id:str,
                             asset_ids:list[str], evidence_ids:list[str]|None=None,
                             aliases:list[str]|None=None, body:str="", source_asset_ids:list[str]|None=None, related_page_ids:list[str]|None=None)->dict:
        """Create a draft Page for human review, never publish or certify it."""
        return call("POST","/pages",{"title":title,"description":description,"concept_key":concept_key,
            "domain_id":domain_id,"asset_ids":asset_ids,"evidence_ids":evidence_ids or [],"aliases":aliases or [],"body":body,"source_asset_ids":source_asset_ids or [],"related_page_ids":related_page_ids or []})

    @mcp.tool()
    def ontology_submit_feedback(search_id:str,asset_id:str,rating:str)->dict:
        """Report helpful, unhelpful or cited context from a returned search receipt."""
        return call("POST","/feedback",{"search_id":search_id,"asset_id":asset_id,"rating":rating,"actor":"mcp"})


if __name__=="__main__":
    mcp.run(transport="stdio")
