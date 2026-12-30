"""Authority-aware semantic catalog retrieval, independent of document ranking.

This is a transparent baseline inspired by OntoRank; not Databricks' algorithm.
Certification precedence applies only to matching concept/domain groups.
"""
from __future__ import annotations
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
import numpy as np

from .documents import normalize
from .knowledge import digest
from .retrieval import bm25, rrf

MEMORY_KINDS = {"page","snippet","knowledge"}


def node_text(n):
    return " ".join([n["title"],n["description"],*n["aliases"],n.get("concept_key","")])


def authority(n):
    if n["kind"]=="page":
        return 1.0 if n["state"]=="certified" else .85
    if n["kind"]=="snippet":
        return .40 if n["source_kind"]=="document" else .30
    if n["kind"]=="knowledge":
        return .55
    # Existing snapshot-bound metadata is modeled, not automatically certified.
    return .70


def rank_context(catalog, query="", kind=None, limit=10, offset=0, *, method="authority", dense=None, feedback=None):
    if method not in ("bm25","authority","hybrid"):
        raise ValueError("Unknown context ranker")
    if not query.strip() or method=="bm25":
        return catalog.lookup(query,kind,limit,offset) | {"ranker":"bm25"}
    if len(query)>500 or not 1<=limit<=100 or not 0<=offset<=1000:
        raise ValueError("Invalid context query")
    if kind and kind not in {n["kind"] for n in catalog.nodes.values()}:
        return catalog.lookup(query,kind,limit,offset) | {"ranker":method}
    nodes = {i:n for i,n in catalog.nodes.items() if kind is None or n["kind"]==kind}
    with closing(sqlite3.connect(":memory:")) as db:
        lexical = bm25(db,[(i,normalize(node_text(n))) for i,n in nodes.items()],query)
    ranked = rrf(lexical,dense or []) if method=="hybrid" else lexical
    if method=="hybrid" and dense is None:
        raise ValueError("Build and select the configured context embedding index first")
    # Reciprocal-rank relevance has a stable scale and does not compare raw
    # FTS and cosine scores. Scope is filtered before ranking.
    relevance = {ident:1/(1+rank*.12) for rank,(ident,_) in enumerate(ranked)}
    groups = defaultdict(list)
    for i,n in nodes.items():
        if n.get("concept_key"):
            groups[(n.get("domain_id"),n["concept_key"])].append(i)
    # Bring modeled definitions into consideration when an observed claim on
    # the same explicit concept/domain matched, even if its text differs.
    for group in groups.values():
        matched = [relevance[i] for i in group if i in relevance]
        if matched:
            for i in group:
                if nodes[i]["kind"]=="page":
                    relevance.setdefault(i,max(matched)*.8)
    results = []
    feedback = feedback or {}
    for i,rel in relevance.items():
        n=nodes[i]
        auth=authority(n)
        fresh=.5
        if n.get("created_at") and n["kind"]=="snippet":
            age=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(n["created_at"])).days)
            fresh=1/(1+age/90)
        counts=feedback.get(i,{})
        positive,negative=counts.get("helpful",0),counts.get("unhelpful",0)
        # Smoothed bounded usage signals never override modeled precedence.
        usefulness=(positive+1)/(positive+negative+2)
        score=.66*rel+.25*auth+.04*fresh+.05*usefulness
        results.append(catalog._summary(n)|{"score":round(score,6),
            "signals":{"relevance":round(rel,4),"authority":auth,"freshness":round(fresh,4),"feedback":round(usefulness,4)},
            **{k:n[k] for k in ("state","domain_id","concept_key","revision","source_digest","source_kind") if k in n}})
    by_id={r["id"]:r for r in results}
    conflicts=[]
    for (domain,key),group in groups.items():
        hits=[by_id[i] for i in group if i in by_id]
        if len(hits)<2: continue
        pages=[r for r in hits if r["kind"]=="page"]
        best=max((r["signals"]["authority"] for r in pages),default=0)
        if pages:
            # Hard precedence within one concept (not across unrelated topics).
            highest=max(r["score"] for r in hits)
            for r in pages:
                if r["signals"]["authority"]==best:
                    r["score"]=max(r["score"],highest+.000001)
        # A shared key means possible conflict, not proven contradiction.
        preferred=[r["id"] for r in pages if r["signals"]["authority"]==best]
        conflicts.append({"domain_id":domain,"concept_key":key,"candidates":[r["id"] for r in hits],
                          "preferred":preferred[0] if len(preferred)==1 else None,
                          "status":"modeled_precedence" if len(preferred)==1 else "needs_review"})
    results.sort(key=lambda r:(-r["score"],r["id"]))
    return {"results":results[offset:offset+limit],"total":len(results),"offset":offset,
            "snapshot_id":catalog.snapshot_id,"ranker":method,"possible_conflicts":conflicts}


def build_context_index(memory,catalog,model,encode):
    if not model: raise ValueError("Configure an embedding model first")
    count=0
    for ident,node in catalog.nodes.items():
        if node["kind"] not in MEMORY_KINDS: continue
        text=node_text(node)
        key=digest([ident,text])
        if memory.context_vector(model,key) is None:
            vector=np.asarray(encode(text),dtype=float)
            if vector.ndim!=1 or not np.isfinite(vector).all() or not np.linalg.norm(vector):
                raise ValueError("Invalid context embedding")
            memory.save_context_vector(model,key,vector.tolist())
        count+=1
    return {"model":model,"indexed":count}


def dense_context(memory,catalog,query,model,encode,kind=None):
    if not model: raise ValueError("Configure an embedding model first")
    q=np.asarray(encode(query),dtype=float)
    if q.ndim!=1 or not np.isfinite(q).all() or not np.linalg.norm(q):
        raise ValueError("Invalid query embedding")
    ranked=[]
    for ident,node in catalog.nodes.items():
        if node["kind"] not in MEMORY_KINDS or (kind and node["kind"]!=kind): continue
        vec=memory.context_vector(model,digest([ident,node_text(node)]))
        if vec is None: raise ValueError("Context index incomplete; rebuild after knowledge changes")
        v=np.asarray(vec,dtype=float)
        if v.shape!=q.shape or not np.isfinite(v).all() or not np.linalg.norm(v):
            raise ValueError("Incompatible context embedding")
        score=float(q@v/(np.linalg.norm(q)*np.linalg.norm(v)))
        if score>0: ranked.append((ident,score))
    return sorted(ranked,key=lambda r:(-r[1],r[0]))
