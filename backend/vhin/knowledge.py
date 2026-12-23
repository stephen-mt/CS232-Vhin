"""Profile authorization over actual Unity native retrieval (no local ranking/index)."""
from __future__ import annotations

import asyncio
from .ontology import tables, tool

TABLE_ASSET = "ASSET_TYPE_UC_TABLE"
URL_ASSET = "ASSET_TYPE_EXTERNAL_URL"
PAGE_ASSET = "ASSET_TYPE_ACCOUNT_PAGE"


def allowed_links(links, allowed):
    """Only expose supported link types. UC tables must be approved and readable."""
    if not isinstance(links, list):
        return False
    for link in links:
        if not isinstance(link, dict) or not isinstance(link.get("asset_id"), str):
            return False
        kind = link.get("asset_type")
        if kind == TABLE_ASSET:
            if link["asset_id"] not in allowed:
                return False
        elif kind not in {URL_ASSET, PAGE_ASSET}:
            # Other catalog/schema/function assets exceed this table-only scope.
            return False
    return True


def scoped_results(result, profile):
    """Filter materialized native hits without changing native rank or fabricating context."""
    if not isinstance(result, dict) or not isinstance(result.get("results"), list):
        raise ValueError("Unexpected native search result")
    allowed = set(profile["datasets"]) | set(profile.get("table_refs", []))
    domains = set(profile["domains"])
    visible = []
    for hit in result["results"]:
        if not isinstance(hit, dict) or not domains.intersection(hit.get("domains") or []):
            continue
        if hit.get("kind") not in {"snippet", "page"}:
            continue
        # Native search gives pages no links/body. Reject raw summaries before hydration.
        if hit["kind"] == "page" and (
            hit.get("state") != "PUBLISHED" or hit.get("detail_verified") is not True
        ):
            continue
        if not allowed_links(hit.get("links"), allowed):
            continue
        if hit.get("data_mapping") and not allowed_links([hit["data_mapping"]], allowed):
            continue
        visible.append(hit)
    return {
        "results": visible,
        "partial": bool(result.get("partial")) or len(visible) != len(result["results"]),
    }


async def effective_scope(cfg, profile):
    """Recheck native READ permissions for each retrieval; profiles are not permission grants."""
    readable = {t["id"]:t["table_id"] for t in await asyncio.to_thread(tables, cfg)}
    approved = [x for x in profile["datasets"] if x in readable]
    return {**profile, "datasets": approved, "table_refs": [readable[x] for x in approved]}


async def page_detail(cfg, profile, asset_id):
    detail = await tool(cfg, "ontology_get_asset_info", {"asset_type": "knowledge_page", "asset_id": asset_id})
    # A page's published domain, body and every native link are checked at read time.
    hit = {
        "kind": "page", "id": detail.get("name"), "title": detail.get("display_name"),
        "domains": [detail.get("domain")], "state": detail.get("state"),
        "description": detail.get("description"), "body": detail.get("body"),
        "links": detail.get("asset_links"), "page_type": detail.get("page_type"),
        "detail_verified": True,
    }
    for field in ("synonyms", "data_mapping", "datatype", "applies_to", "column",
                  "origin", "destination", "cardinality", "axioms"):
        if field in detail:
            hit[field] = detail[field]
    if not scoped_results({"results": [hit]}, profile)["results"]:
        raise ValueError("Knowledge page is outside the approved profile scope")
    return hit


async def search(cfg, query, profile=None):
    if not query.strip() or len(query) > 200:
        raise ValueError("Query must be 1–200 characters")
    raw = await tool(cfg, "ontology_search", {"search_query": query, "max_results": 10})
    # Native MCP has no domain filter/pagination argument. Filter its real top ten,
    # preserve native order and flag incompleteness rather than fake reranking.
    scope = await effective_scope(cfg, profile) if profile else None
    hits = []
    for hit in raw["results"]:
        if hit.get("kind") == "page":
            if hit.get("state") != "PUBLISHED":
                continue
            try:
                if scope:
                    detail = await page_detail(cfg, scope, hit["id"])
                else:
                    page = await tool(cfg, "ontology_get_asset_info", {"asset_type": "knowledge_page", "asset_id": hit["id"]})
                    if page.get("state") != "PUBLISHED":
                        continue
                    detail = {**hit, "body": page.get("body"), "links": page.get("asset_links", [])}
                hits.append({**detail, "rank": hit.get("rank")})
            except ValueError:
                continue
        elif hit.get("kind") == "snippet":
            hits.append(hit)
    enriched = {"results": hits, "partial": bool(raw.get("partial")) or len(hits) != len(raw["results"])}
    return scoped_results(enriched, scope) if scope else enriched
