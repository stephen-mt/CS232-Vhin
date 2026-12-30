"""Local, version-bound asset trust and domain membership.

These are persisted workspace metadata, not Unity Catalog ACLs. Certification
attests to a specific asset version; deprecation remains until explicitly cleared.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque

ASSET_KINDS = {"dataset", "metric", "document", "concept"}


def fingerprint(catalog, ident):
    n=catalog.nodes.get(ident)
    if not n or n["kind"] not in ASSET_KINDS:
        raise ValueError("Select a dataset, metric, document or concept")
    # Stable source content and semantic metadata only. Do not include trust,
    # request scope, or ephemeral search results in the certification identity.
    base={k:n.get(k) for k in ("id","kind","title","description","aliases")}
    kind=n["kind"]
    if kind=="dataset":
        base.update(snapshot=n.get("publication_id") or catalog.base_snapshot_id,
                    columns=[{k:c.get(k) for k in ("name","type","nullable")} for c in n.get("columns",[])],
                    grain=n.get("grain"),key=n.get("key"))
    elif kind=="metric":
        base.update(snapshot=catalog.base_snapshot_id,definition=n.get("definition"))
    elif kind=="document":
        base.update(sha256=n.get("sha256"),generation=n.get("generation"),classification=n.get("classification"))
    else:
        base.update(snapshot=catalog.base_snapshot_id,
                    refs=sorted(r["to"] for r in catalog.relationships if r["from"]==ident and r["kind"]=="describes"))
    # Bind dependent semantic assets to underlying versions, not only names.
    if kind in ("metric","concept","dataset"):
        deps=[]
        for r in catalog.relationships:
            if r["from"]!=ident or r["kind"] not in ("computed_from","describes","derived_from"): continue
            dep=catalog.nodes.get(r["to"])
            if dep and dep["kind"] in ("dataset","document") and dep["id"]!=ident:
                # Published tables may depend on documents; no table-to-table
                # recursive walk, avoiding cycles in arbitrary catalog metadata.
                if dep["kind"]=="document": deps.append([dep["id"],dep.get("sha256"),dep.get("generation")])
                else: deps.append([dep["id"],dep.get("publication_id") or catalog.base_snapshot_id])
        base["dependencies"]=sorted(deps)
    return hashlib.sha256(json.dumps(base,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()


def attach_trust(catalog, records):
    by_id={r["asset_id"]:r for r in records}
    # Fingerprints are calculated only for reviewed assets; the full catalog
    # can be large. New reviews compute the corresponding version on demand.
    for ident,node in catalog.nodes.items():
        if node["kind"] not in ASSET_KINDS: continue
        r=by_id.get(ident)
        status="unreviewed"
        if r:
            version=fingerprint(catalog,ident)
            stale=r["version"]!=version
            status=r["state"] if not stale or r["state"]=="deprecated" else "unreviewed"
            node["trust"]={"state":status,"reviewed_version":r["version"],"version":version,
                           "stale":stale,"reason":r["reason"],"updated_at":r["created_at"]}
        else:
            node["trust"]={"state":status,"stale":False}
        if status=="deprecated": node["context_excluded"]="deprecated"
    # A metric, concept, or extracted table depending on deprecated data
    # must not silently re-enter context via a different asset.
    reverse=defaultdict(set)
    for r in catalog.relationships:
        if r["kind"] in ("computed_from","describes","derived_from"):
            reverse[r["to"]].add(r["from"])
    queue=deque(i for i,n in catalog.nodes.items() if n.get("context_excluded"))
    while queue:
        ident=queue.popleft()
        for dep in reverse[ident]:
            if dep in catalog.nodes and not catalog.nodes[dep].get("context_excluded"):
                catalog.nodes[dep]["context_excluded"]="deprecated_dependency"
                queue.append(dep)


def attach_memberships(catalog, records):
    # Local overrides apply to both YAML and workspace-defined domains.
    overrides={(r["domain_id"],r["asset_id"]):r["assigned"] for r in records}
    catalog.relationships=[r for r in catalog.relationships
        if r["kind"]!="contains" or overrides.get((r["from"],r["to"]),True)]
    catalog._relationship_keys={json.dumps(r,sort_keys=True,ensure_ascii=False) for r in catalog.relationships}
    for (domain,asset),assigned in overrides.items():
        if assigned and catalog.nodes.get(domain,{}).get("kind")=="domain" and catalog.nodes.get(asset,{}).get("kind") in ASSET_KINDS:
            catalog._link(domain,asset,"contains")
    return catalog


def domain_members(catalog, domain):
    if catalog.nodes.get(domain,{}).get("kind")!="domain":
        raise ValueError("Unknown domain")
    children=defaultdict(set)
    for r in catalog.relationships:
        if r["kind"]=="contains": children[r["from"]].add(r["to"])
    found={domain}; queue=deque([domain])
    while queue:
        current=queue.popleft()
        for ident in children[current]:
            if ident in catalog.nodes and ident not in found:
                found.add(ident)
                if catalog.nodes[ident]["kind"]=="domain": queue.append(ident)
    return found


def context_ids(catalog, domain=None):
    scoped=domain_members(catalog,domain) if domain else set(catalog.nodes)
    # Inactive document versions are still browseable; explicit historical
    # conversation scope deliberately marks them allowed in the catalog.
    return {i for i in scoped if not catalog.nodes[i].get("context_excluded")}
