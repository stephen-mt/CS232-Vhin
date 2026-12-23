"""Thin native Unity Catalog/ontology adapter. Never copies knowledge into Vhin."""
from __future__ import annotations
from pathlib import Path
from urllib.parse import urlsplit, unquote
import re, json
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from unitycatalog.knowledge.client import KnowledgeClient
from unitycatalog.knowledge.errors import KnowledgeApiError
from .config import Config

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")
def client(cfg: Config, admin=False):
    return KnowledgeClient(cfg.uc_url,cfg.token(admin),timeout=15,max_retries=1)

def table_name(table):
    return ".".join(table[k] for k in ("catalog_name","schema_name","name"))

def path_for(cfg,table):
    loc=urlsplit(table.get("storage_location") or "")
    if loc.scheme != "file" or loc.netloc not in {"","localhost"}:
        raise ValueError("Only local registered Parquet tables are supported")
    p=Path(unquote(loc.path)).resolve()
    roots=(cfg.retail_root,(cfg.state/"uploads").resolve())
    if not any(p.is_relative_to(r) and p != r for r in roots) or not p.is_dir():
        raise ValueError("Table is outside approved local storage")
    files=list(p.glob("*.parquet"))
    if not files or any(not x.resolve().is_relative_to(p) or not x.is_file() for x in files):
        raise ValueError("Invalid Parquet dataset files")
    return p

def tables(cfg: Config):
    c=client(cfg)
    out=[]
    if not IDENTIFIER_RE.fullmatch(cfg.catalog): raise ValueError("Invalid configured catalog")
    for schema_info in c.list_schemas(cfg.catalog):
        schema=schema_info["name"]
        if not IDENTIFIER_RE.fullmatch(schema): continue
        try: candidates=list(c.list_tables(cfg.catalog,schema))
        except KnowledgeApiError as e:
            if e.status in (403,404): continue
            raise
        for t in candidates:
            name=table_name(t)
            if not TABLE_RE.fullmatch(name): continue
            try:
                c.generate_temporary_table_credentials(t["table_id"],"READ")
                path_for(cfg,t)
            except (KnowledgeApiError,ValueError,KeyError): continue
            out.append({"id":name,"table_id":t["table_id"],"name":t["name"],"description":t.get("comment") or "",
                "columns":[{"name":x["name"],"type":x.get("type_text") or x.get("type_name","UNKNOWN")} for x in t.get("columns",[]) ]})
    return out

def resolve(cfg: Config, names: list[str]):
    if not names or len(names)>12: raise ValueError("Select between 1 and 12 approved datasets")
    c=client(cfg)
    paths={}
    for name in names:
        if not TABLE_RE.fullmatch(name) or name.split(".")[0]!=cfg.catalog: raise ValueError("Dataset is outside the configured catalog")
        t=c.get_table(name)
        c.generate_temporary_table_credentials(t["table_id"],"READ")
        paths[name]=str(path_for(cfg,t))
    return paths

async def tool(cfg: Config,name: str,args: dict):
    if name not in {"ontology_search","ontology_get_asset_info","ontology_list_domains"}:
        raise ValueError("Ontology tool is not allowed")
    async with streamablehttp_client(cfg.uc_url+"/api/2.1/unity-catalog/mcp/ontology",
                                     headers={"Authorization":"Bearer "+cfg.token()}) as streams:
        async with ClientSession(streams[0],streams[1]) as s:
            await s.initialize()
            result=await s.call_tool(name,args)
            data=result.structuredContent
            if data is None:
                try: data=json.loads(result.content[0].text)
                except (ValueError,IndexError,AttributeError): raise RuntimeError("Unexpected ontology response") from None
            if result.isError: raise ValueError("Native ontology tool refused the request")
            return data
