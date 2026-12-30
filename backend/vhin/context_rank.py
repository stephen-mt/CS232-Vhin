"""Scoped lexical/semantic retrieval with configurable, inspectable ranking signals.

Authority is a policy signal, not a learned truth score. Relevance gates are
independent of weights; no choice of weights can admit an unrelated candidate.
"""
from __future__ import annotations
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import math
import re
import sqlite3
from typing import Literal
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .documents import normalize
from .knowledge import digest
from .ontology import KINDS
from .retrieval import bm25
from .trust import context_ids

MEMORY_KINDS = {"page","snippet","knowledge"}
SIGNALS = ("lexical","semantic","authority","freshness","feedback","graph","usage")


class RankingWeights(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    lexical: float = Field(default=.35, ge=0, le=100)
    semantic: float = Field(default=.28, ge=0, le=100)
    authority: float = Field(default=.20, ge=0, le=100)
    freshness: float = Field(default=.04, ge=0, le=100)
    feedback: float = Field(default=.05, ge=0, le=100)
    graph: float = Field(default=.05, ge=0, le=100)
    usage: float = Field(default=.03, ge=0, le=100)

    @model_validator(mode="after")
    def nonzero(self):
        if not sum(self.model_dump().values()):
            raise ValueError("At least one ranking weight must be positive")
        return self

    def effective(self, method):
        raw = self.model_dump()
        if method != "hybrid": raw["semantic"] = 0
        total = sum(raw.values())
        if not total: raise ValueError("Enable a weight supported by the selected ranker")
        return {k:v/total for k,v in raw.items()}


class RankingProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    agent_ranker: Literal["auto","bm25","authority","hybrid"] = "auto"
    weights: RankingWeights = Field(default_factory=RankingWeights)
    min_cosine: float = Field(default=.35, gt=0, le=1)
    min_lexical_coverage: float = Field(default=.15, gt=0, le=1)
    freshness_half_life_days: float = Field(default=90, gt=0, le=3650)

    @model_validator(mode="after")
    def compatible(self):
        # Auto can fall back to lexical authority if the vector index is unavailable.
        self.weights.effective("authority" if self.agent_ranker in ("auto","authority") else "hybrid")
        return self


def semantic_text(n):
    # UUIDs are lexical identifiers, not meaningful embedding content.
    return " ".join([n["title"],n["description"],*n["aliases"],n.get("concept_key",""),n.get("body","")])


def node_text(n):
    return n["id"]+" "+semantic_text(n)


def terms(s):
    # Same tokenizer intent as the SQLite FTS query, including accent folding.
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFD",normalize(s)) if unicodedata.category(c)!="Mn")
    return set(re.findall(r'[^\W_]+',s))


def authority(n):
    if n["kind"]=="page": return 1.0 if n["state"]=="certified" else .85
    if n["kind"]=="snippet":
        base={"document":.45,"catalog":.45,"sql":.35}.get(n["source_kind"],.35)
        return min(.70,base+(.15 if n.get("certified_source_ids") else 0))
    if n.get("trust",{}).get("state")=="certified": return .95
    if n["kind"]=="knowledge": return .55
    return .70


def group_key(n):
    # Never assert concept identity across unknown domains.
    return (n["domain_id"],n["concept_key"]) if n.get("domain_id") and n.get("concept_key") else None


def graph_support(catalog, direct, allowed=None):
    """One-hop degree-normalized support over explicit, non-container links.

    No new candidate is admitted from the graph alone. Domains can contain
    unrelated assets, so containment is not evidence of relevance.
    """
    adjacency=defaultdict(set)
    allowed=set(catalog.nodes) if allowed is None else allowed
    for edge in catalog.relationships:
        if edge["kind"]=="contains": continue
        a,b=edge["from"],edge["to"]
        if a in allowed and b in allowed and a!=b:
            adjacency[a].add(b); adjacency[b].add(a)
    return {i:sum(direct.get(j,0)/math.sqrt(len(adjacency[j])) for j in neighbors)/len(neighbors)
            for i,neighbors in adjacency.items() if neighbors}


def rank_context(catalog, query="", kind=None, limit=10, offset=0, *, method="authority", dense=None, feedback=None, profile=None, domain_id=None, usage=None):
    if method not in ("bm25","authority","hybrid"): raise ValueError("Unknown context ranker")
    if kind is not None and kind not in KINDS: raise ValueError("Unknown ontology asset type")
    if len(query)>500 or not 1<=limit<=100 or offset<0: raise ValueError("Invalid context query")
    profile=profile or RankingProfile()
    eligible=context_ids(catalog,domain_id)
    if not query.strip() or method=="bm25":
        return catalog.lookup(query,kind,limit,offset,eligible_ids=eligible) | {"ranker":"bm25","possible_conflicts":[],"domain_id":domain_id}
    if method=="hybrid" and dense is None:
        raise ValueError("Build the configured context embedding index first")
    weights=profile.weights.effective(method)
    # Use all scoped assets for matching and group precedence, then apply the
    # requested kind to the output. A kind-filtered result never claims a
    # snippet overrides an existing modeled Page.
    nodes={i:n for i,n in catalog.nodes.items() if i in eligible}
    with closing(sqlite3.connect(":memory:")) as db:
        lexical=bm25(db,[(i,normalize(node_text(n))) for i,n in nodes.items()],query)
    qt=terms(query)
    lex={}
    for rank,(ident,raw) in enumerate(lexical):
        coverage=len(qt & terms(node_text(nodes[ident])))/max(1,len(qt))
        exact=normalize(query.strip())==normalize(ident) or normalize(query.strip())==normalize(ident.split(":",1)[-1])
        if exact or coverage>=profile.min_lexical_coverage:
            # FTS orders lexical matches; coverage retains absolute query overlap.
            lex[ident]=1.0 if exact else coverage*(.7+.3/(1+.12*rank))
    sem={i:max(0,min(1,float(s))) for i,s in (dense or []) if i in nodes and math.isfinite(s) and s>=profile.min_cosine} if method=="hybrid" else {}
    direct={i:max(lex.get(i,0),sem.get(i,0)) for i in lex.keys()|sem.keys()}
    groups=defaultdict(list)
    for i,n in nodes.items():
        if key:=group_key(n): groups[key].append(i)
    expanded={}
    for group in groups.values():
        matched=[direct[i] for i in group if i in direct]
        if matched:
            for i in group:
                if nodes[i]["kind"]=="page" and i not in direct:
                    expanded[i]=max(matched)
    graph=graph_support(catalog,direct,eligible)
    results=[]
    for i in sorted(direct.keys()|expanded.keys()):
        n=nodes[i]
        fresh=.5
        if stamp:=n.get("created_at") or n.get("updated_at"):
            age=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(stamp)).total_seconds()/86400)
            fresh=2**(-age/profile.freshness_half_life_days)
        counts=(feedback or {}).get(i,{})
        positive,negative=counts.get("helpful",0),counts.get("unhelpful",0)
        signals={"lexical":lex.get(i,0),"semantic":sem.get(i,0),"authority":authority(n),
                 "freshness":fresh,"feedback":(positive+1)/(positive+negative+2),"graph":graph.get(i,0),
                 "usage":1-math.exp(-(usage or {}).get(i,0)/5)}
        contributions={k:weights[k]*signals[k] for k in SIGNALS}
        score=sum(contributions.values())
        results.append(catalog._summary(n)|{"score":score,"signals":signals,"contributions":contributions,
            "matched_by":[k for k,hit in (("lexical",i in lex),("semantic",i in sem),("modeled_context",i in expanded)) if hit],
            **{k:n[k] for k in ("state","domain_id","concept_key","revision","source_digest","source_kind") if k in n}})
    by_id={r["id"]:r for r in results}; conflicts=[]
    # Keep the mathematical score honest. Enforce modeled precedence as a
    # separate ordering constraint, not an inflated score.
    ordered=sorted(results,key=lambda r:(-r["score"],r["id"]))
    order_index={r["id"]:i for i,r in enumerate(ordered)}
    lifted={}; lifted_ids=set()
    for (domain,key),group in groups.items():
        hits=[by_id[i] for i in group if i in by_id]
        if len(hits)<2: continue
        pages=[r for r in hits if r["kind"]=="page"]
        best=max((r["signals"]["authority"] for r in pages),default=0)
        preferred=[r for r in pages if r["signals"]["authority"]==best]
        if preferred:
            anchor=min(order_index[r["id"]] for r in hits)
            preferred.sort(key=lambda r:order_index[r["id"]])
            lifted[anchor]=preferred
            lifted_ids.update(r["id"] for r in preferred)
        conflicts.append({"domain_id":domain,"concept_key":key,"candidates":[r["id"] for r in hits],
                          "preferred":preferred[0]["id"] if len(preferred)==1 else None,
                          "status":"modeled_precedence" if len(preferred)==1 else "needs_review"})
    ordered=[item for pos,r in enumerate(ordered) for item in (lifted.get(pos,[])+([] if r["id"] in lifted_ids else [r]))]
    filtered=[r for r in ordered if kind is None or r["kind"]==kind]
    page_ids={r["id"] for r in filtered[offset:offset+limit]}
    conflicts=[c|{"candidate_count":len(c["candidates"]),"candidates":c["candidates"][:40]} for c in conflicts if page_ids.intersection(c["candidates"])]
    for r in filtered:
        r["score"]=round(r["score"],6)
        for k in ("signals","contributions"): r[k]={a:round(v,6) for a,v in r[k].items()}
    return {"results":filtered[offset:offset+limit],"total":len(filtered),"offset":offset,"snapshot_id":catalog.snapshot_id,
            "ranker":method,"weights":weights,"thresholds":{"min_cosine":profile.min_cosine,"min_lexical_coverage":profile.min_lexical_coverage},
            "possible_conflicts":conflicts,"abstained":not filtered,"domain_id":domain_id}


def vector_key(ident,node):
    # Invalidate when the actual embedding text changes (including this schema).
    return digest(["context-v3",ident,semantic_text(node)])


def build_context_index(memory,catalog,model,encode):
    if not model: raise ValueError("Configure an embedding model first")
    count=created=0
    eligible=context_ids(catalog)
    for ident,node in catalog.nodes.items():
        if ident not in eligible or node["kind"] not in MEMORY_KINDS: continue
        key=vector_key(ident,node)
        if memory.context_vector(model,key) is None:
            vector=np.asarray(encode(semantic_text(node)),dtype=float)
            if vector.ndim!=1 or not np.isfinite(vector).all() or not np.linalg.norm(vector):
                raise ValueError("Invalid context embedding")
            memory.save_context_vector(model,key,vector.tolist()); created+=1
        count+=1
    return {"model":model,"indexed":count,"created":created}


def dense_context(memory,catalog,query,model,encode,kind=None,domain_id=None):
    if not model: raise ValueError("Configure an embedding model first")
    # Validate coverage before calling the provider. Use a single DB read rather
    # than opening a write transaction for every candidate.
    eligible=context_ids(catalog,domain_id)
    candidates={i:vector_key(i,n) for i,n in catalog.nodes.items() if i in eligible and n["kind"] in MEMORY_KINDS}
    vectors=memory.context_vectors(model,candidates.values())
    if any(key not in vectors for key in candidates.values()):
        raise ValueError("Context index incomplete; rebuild after knowledge changes")
    if not candidates: return []
    q=np.asarray(encode(query),dtype=float)
    if q.ndim!=1 or not np.isfinite(q).all() or not np.linalg.norm(q):
        raise ValueError("Invalid query embedding")
    ranked=[]
    for ident,key in candidates.items():
        v=np.asarray(vectors[key],dtype=float)
        if v.shape!=q.shape or not np.isfinite(v).all() or not np.linalg.norm(v):
            raise ValueError("Incompatible context embedding")
        score=float(q@v/(np.linalg.norm(q)*np.linalg.norm(v)))
        ranked.append((ident,score))
    return sorted(ranked,key=lambda r:(-r[1],r[0]))
