"""Omnigent owns persistence; this module exposes only public transcript fields."""
from __future__ import annotations
import json
from omnigent_client import OmnigentClient
from .store import read
from .profiles import runtime_name

def upstream(cfg): return OmnigentClient(base_url=cfg.omni_url,timeout=15)

def public_item(item):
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
        value=item.get("output")
        if isinstance(value,str):
            try: value=json.loads(value)
            except ValueError: value=None
        rid=value.get("id") if isinstance(value,dict) and "rows" in value else None
        return {**common,"call_id":item.get("call_id"),"result_id":rid}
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
    out=[v for item in reversed(page.data) if (v:=public_item(item))]
    return {**summary(s),"items":out,"history_truncated":page.has_more}

def public_event(event):
    kind=event.type
    if kind=="response.output_text.delta":
        return {"type":"delta","text":event.delta[:16000]}
    if kind=="response.output_item.done":
        item=public_item(event.item)
        return {"type":"item","item":item} if item else None
    if kind in {"session.status","response.completed","response.failed","response.cancelled","response.incomplete"}:
        return {"type":"refresh"}
    return None
