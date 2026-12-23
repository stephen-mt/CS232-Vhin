"""Omnigent owns persistence; this module exposes only public transcript fields."""
from __future__ import annotations
import json
from urllib.parse import urlsplit
from omnigent_client import OmnigentClient
from .store import read
from .profiles import runtime_name

def upstream(cfg): return OmnigentClient(base_url=cfg.omni_url,timeout=15)

def decode_tool_output(value):
    # Upstream serializes MCP content blocks or a JSON dictionary.
    for _ in range(3):
        if isinstance(value,str):
            if len(value)>512000:return None
            try:value=json.loads(value)
            except ValueError:return None
        elif isinstance(value,list) and len(value)==1 and isinstance(value[0],dict) and value[0].get("type")=="text":
            value=value[0].get("text")
        else:break
    return value if isinstance(value,dict) else None

def public_item(item,cfg=None,profile_id=None):
    if not isinstance(item,dict): return None
    kind=item.get("type")
    common={"id":item.get("id"),"kind":kind,"status":item.get("status")}
    if kind=="message" and not item.get("is_meta") and item.get("role") in ("user","assistant"):
        text="".join(x.get("text") or "" for x in item.get("content",[]) if x.get("type") in ("input_text","output_text","text"))
        return {**common,"role":item["role"],"text":text[:60000]}
    if kind=="function_call":
        return {**common,"name":str(item.get("name") or "tool")[:120],"call_id":item.get("call_id")}
    if kind=="function_call_output":
        # Only expose result ID from our adapter, never arbitrary raw tool output.
        value=decode_tool_output(item.get("output"))
        rid=None
        if cfg and profile_id and value and isinstance(value.get("id"),str) and "rows" in value:
            try:
                saved=read(cfg.state/"results",value["id"])
                if saved["profile_id"]==profile_id:rid=saved["id"]
            except (KeyError,ValueError):pass
        cid=None
        if cfg and profile_id and value and isinstance(value.get("chart_id"),str):
            try:
                artifact=read(cfg.state/"charts",value["chart_id"])
                result=read(cfg.state/"results",artifact["result_id"])
                if artifact["profile_id"]==result["profile_id"]==profile_id and artifact["result_id"]==value.get("result_id"):
                    cid=artifact["id"]
                    rid=result["id"]
            except (KeyError,ValueError):pass
        sources=[]
        hits=(value.get("results",[]) if value else [])
        if value and value.get("kind") in {"page","snippet"}:hits=[value]
        if isinstance(hits,list):
            for h in hits[:10]:
                if not isinstance(h,dict) or h.get("kind") not in {"page","snippet"}:continue
                for link in h.get("links",[]) or []:
                    if not isinstance(link,dict) or link.get("category")!="SOURCE" or link.get("asset_type")!="ASSET_TYPE_EXTERNAL_URL":continue
                    url=link.get("asset_id")
                    if isinstance(url,str) and len(url)<=2048:
                        try:parts=urlsplit(url)
                        except ValueError:continue
                        if parts.scheme in {"http","https"} and parts.hostname and not parts.username and not parts.password:
                            cite={"title":str(h.get("title") or "Unity source")[:200],"url":url}
                            if cite not in sources:sources.append(cite)
        return {**common,"call_id":item.get("call_id"),"result_id":rid,"chart_id":cid,"sources":sources[:20]}
    if kind=="error": return {**common,"text":"The upstream execution reported an error."}
    return None

def summary(s):
    return {"id":s.id,"profile_id":s.labels.get("vhin_profile"),"title":s.title,"status":s.status,
        "created_at":s.created_at,"updated_at":s.updated_at}

async def owned(cfg,client,sid):
    s=await client.sessions.get(sid)
    profile_id=s.labels.get("vhin_profile")
    if not profile_id: raise KeyError(sid)
    read(cfg.state/"agents",profile_id)
    if s.agent_name!=runtime_name(profile_id): raise KeyError(sid)
    return s

async def snapshot(cfg,client,sid):
    s=await owned(cfg,client,sid)
    page=await client.sessions.list_items(sid,limit=200,order="desc")
    out=[v for item in reversed(page.data) if (v:=public_item(item,cfg,s.labels.get("vhin_profile")))]
    return {**summary(s),"items":out,"history_truncated":page.has_more}

def public_event(event,cfg=None,profile_id=None):
    kind=event.type
    if kind=="response.output_text.delta":
        return {"type":"delta","text":event.delta[:16000]}
    if kind=="response.output_item.done":
        item=public_item(event.item,cfg,profile_id)
        return {"type":"item","item":item} if item else None
    if kind in {"session.status","response.completed","response.failed","response.cancelled","response.incomplete"}:
        return {"type":"refresh"}
    return None
