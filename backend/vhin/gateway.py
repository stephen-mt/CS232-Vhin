"""Optional loopback MCP surface with server-bound scopes.

The browser UI remains a trusted single-owner local application. This is not
an OAuth server or a replacement for a catalog authorization system.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import os
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from .context import Mode, KnowledgeDraft


def principal(header: str | None):
    """Fail closed; only SHA-256 token digests are configured on the server."""
    if not header or not header.startswith("Bearer "):
        return None
    token=header[7:]
    if not 24<=len(token)<=512:return None
    digest=hashlib.sha256(token.encode()).hexdigest()
    try:
        clients=json.loads(os.getenv("VHIN_MCP_CLIENTS_JSON","{}"))
        if not isinstance(clients,dict):return None
        for name,config in clients.items():
            if not isinstance(config,dict):continue
            expected=config.get("token_sha256")
            if isinstance(expected,str) and len(expected)==64 and hmac.compare_digest(digest,expected):
                if not isinstance(config.get("profile_id"),str):return None
                return name,config
    except (ValueError,TypeError):pass
    return None


class RequireClient:
    def __init__(self, app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]=="http":
            header=dict(scope.get("headers",[])).get(b"authorization",b"").decode("latin-1")
            if not principal(header):
                await JSONResponse({"detail":"A configured MCP client bearer token is required"},status_code=401,headers={"WWW-Authenticate":"Bearer"})(scope,receive,send)
                return
        await self.app(scope,receive,send)


def create_gateway(call, profile_lookup):
    server=FastMCP("Vhin scoped ontology",stateless_http=True,json_response=True,streamable_http_path="/",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=["127.0.0.1:*","localhost:*","api:*"],allowed_origins=[]))
    def identity(ctx,tool,write=False):
        req=ctx.request_context.request
        client=principal(req.headers.get("authorization") if req else None)
        if not client:raise ValueError("Unauthorized MCP client")
        name,config=client
        p=profile_lookup(config["profile_id"])
        if tool!="ontology_submit_feedback" and tool not in p["tools"]:raise ValueError("Tool outside configured profile")
        if write and config.get("write") is not True:raise ValueError("Client is read-only")
        return name,p,{"domains":p["domains"],"datasets":p["datasets"]}

    @server.tool()
    async def ontology_search(query:str,ctx:Context,top_k:int=6)->dict:
        """Retrieve ranked business knowledge using the authenticated client's scope and retrieval mode."""
        _,p,scope=identity(ctx,"ontology_search")
        return await call("ontology_search",{"query":query,"scope":scope,"mode":p["mode"],"top_k":top_k})

    @server.tool()
    async def ontology_get_asset_info(asset_name_or_id:str,ctx:Context)->dict:
        """Inspect permitted asset or knowledge details."""
        _,_,scope=identity(ctx,"ontology_get_asset_info")
        return await call("ontology_get_asset_info",{"asset_name_or_id":asset_name_or_id,"scope":scope})

    @server.tool()
    async def ontology_list_domains(ctx:Context)->list[dict]:
        """List domains in the configured profile."""
        _,_,scope=identity(ctx,"ontology_list_domains")
        return await call("ontology_list_domains",{"scope":scope})

    @server.tool()
    async def ontology_create_page(domain_id:str,title:str,concept_key:str,body:str,ctx:Context,assets:list[str]|None=None,synonyms:list[str]|None=None)->dict:
        """Propose a Draft Page; never publish or certify it."""
        _,_,scope=identity(ctx,"ontology_create_page",True)
        draft=KnowledgeDraft(domain_id=domain_id,title=title,concept_key=concept_key,body=body,assets=assets or [],synonyms=synonyms or [])
        return await call("ontology_create_page",{"draft":draft.model_dump(),"scope":scope})

    @server.tool()
    async def ontology_submit_feedback(session_id:str,turn_id:str,used_ids:list[str],ctx:Context,search_ids:list[str]|None=None,verdict:str="used",correction:str="")->dict:
        """Report knowledge used, or explicit helpful/unhelpful feedback."""
        name,_,scope=identity(ctx,"ontology_submit_feedback",True)
        return await call("ontology_submit_feedback",{"session_id":f"mcp:{name}:{session_id}"[:200],"turn_id":turn_id,"used_ids":used_ids,"search_ids":search_ids or [],"verdict":verdict,"correction":correction,"scope":scope})
    return server
