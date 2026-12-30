"""A small, explicit semantic ontology over live assets.

Definitions are explicit, snapshot-bound YAML. Catalog lookup never augments or
re-ranks document evidence, and relationships do not execute SQL automatically.
"""
from __future__ import annotations

import os
import json
from contextlib import closing
import sqlite3
from pathlib import Path

import sqlglot
from sqlglot import exp
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .documents import normalize
from .metrics import definitions, compile_metric, MetricQuery
from .retrieval import bm25

KINDS = ("domain", "dataset", "metric", "concept", "document", "knowledge", "page", "snippet")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DatasetMetadata(Strict):
    title: str = Field(min_length=1,max_length=200)
    description: str = Field(max_length=2000)
    grain: str = Field(max_length=500)
    key: list[str] = Field(max_length=10)
    aliases: list[str] = Field(default_factory=list,max_length=30)


class Concept(Strict):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    title: str = Field(min_length=1,max_length=200)
    description: str = Field(max_length=2000)
    aliases: list[str] = Field(default_factory=list,max_length=30)
    assets: list[str] = Field(default_factory=list,max_length=30)


class Domain(Concept):
    parent: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,80}$")


class KnowledgeInput(Strict):
    """User-authored context; links are references, not a certification."""
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=3000)
    aliases: list[str] = Field(default_factory=list, max_length=10)
    asset_ids: list[str] = Field(default_factory=list, max_length=10)
    evidence_ids: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("title", "description")
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError("Enter a title and context")
        return value.strip()

    @field_validator("aliases", "asset_ids", "evidence_ids")
    @classmethod
    def unique_values(cls, values):
        if any(not v.strip() or len(v)>220 for v in values):
            raise ValueError("Invalid alias or reference")
        return list(dict.fromkeys(v.strip() for v in values))

    @model_validator(mode="after")
    def linked(self):
        if not self.asset_ids and not self.evidence_ids:
            raise ValueError("Link at least one semantic asset or source evidence")
        return self


class Relation(Strict):
    left: str = Field(alias="from")
    right: str = Field(alias="to")
    cardinality: str = Field(max_length=100)
    left_columns: list[str] = Field(min_length=1,max_length=10)
    right_columns: list[str] = Field(min_length=1,max_length=10)
    join_condition: str = Field(max_length=1000)
    note: str = Field(max_length=1000)


class DocumentLink(Strict):
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    asset: str = Field(max_length=200)
    note: str = Field(max_length=1000)


class CatalogConfig(Strict):
    snapshot_id: str | None = None
    demo_version: str | None = None
    datasets: dict[str,DatasetMetadata] = Field(default_factory=dict,max_length=64)
    domains: list[Domain] = Field(default_factory=list,max_length=30)
    concepts: list[Concept] = Field(default_factory=list,max_length=100)
    relationships: list[Relation] = Field(default_factory=list,max_length=100)
    document_links: list[DocumentLink] = Field(default_factory=list,max_length=100)


def _matches_snapshot(entry, manifest):
    if entry.get("snapshot_id"):
        return entry["snapshot_id"] == manifest.get("base_snapshot_id",manifest.get("snapshot_id"))
    return bool(entry.get("demo_version") and entry["demo_version"] == manifest.get("demo_version"))


def _columns(table):
    return {column["name"] for column in table.get("columns", [])}


def _valid_metric(metric, tables):
    """Do not advertise a metric that cannot resolve against the live schema."""
    table = tables[metric["base_table"]]
    names = _columns(table)
    required = set(metric.get("allowed_dimensions", [])) | set(metric.get("default_filters", {}))
    required.add(metric["time_column"])
    expression = sqlglot.parse_one(metric["sql_expression"], read="duckdb")
    required.update(c.name for c in expression.find_all(exp.Column))
    if not required.issubset(names):
        raise ValueError("Metric columns missing from snapshot")
    compile_metric(metric, MetricQuery(metric_id=metric["id"]), list(tables))


class Ontology:
    def __init__(self, manifest, documents, *, document_ids=None, root=None, metrics=None):
        self.snapshot_id = manifest.get("snapshot_id")
        self.base_snapshot_id = manifest.get("base_snapshot_id",self.snapshot_id)
        self.tables = manifest.get("tables", {})
        self.nodes = {}
        self.relationships = []
        self._relationship_keys = set()
        self.metrics = {}
        self.warnings = []
        root = Path(root or os.getenv("VHIN_ONTOLOGY_DIR", "ontology"))
        configs = []
        for path in sorted(root.glob("*.yaml")):
            try:
                config = CatalogConfig.model_validate(yaml.safe_load(path.read_text())).model_dump(by_alias=True)
                if _matches_snapshot(config, manifest):
                    configs.append((path.name, config))
            except (OSError, ValueError, yaml.YAMLError, ValidationError) as exc:
                self.warnings.append(f"{path.name}: {type(exc).__name__}")
        for name, table in self.tables.items():
            self._put("dataset:"+name, "dataset", name, table.get("description","Registered snapshot table."), {
                "table": name, "row_count": table["row_count"],
                "columns": table["columns"], "grain": table.get("grain"), "key": table.get("key",[]),
                "source": "Document extraction" if table.get("publication_id") else "snapshot manifest",
                **({k:table[k] for k in ("publication_id","source_document_ids","provenance_table")} if table.get("publication_id") else {}),
            })
        for path, config in configs:
            for name, extra in config.get("datasets", {}).items():
                ident = "dataset:"+name
                if ident not in self.nodes:
                    self.warnings.append(f"{path}: missing dataset {name}")
                    continue
                key = extra.get("key", [])
                if not set(key).issubset(_columns(self.tables[name])):
                    self.warnings.append(f"{path}: invalid key for {name}")
                    continue
                node = self.nodes[ident]
                if node["source"] != "snapshot manifest":
                    self.warnings.append(f"{path}: duplicate dataset metadata {name}")
                    continue
                node.update(title=extra.get("title", name), description=extra.get("description", ""),
                            grain=extra.get("grain"), key=key, aliases=extra.get("aliases", []),
                            source=path)
                if len(key) == 1:
                    col = next(c for c in self.tables[name]["columns"] if c["name"] == key[0])
                    node["key_check"] = ("unique_nonnull" if col.get("distinct_count")==node["row_count"] and
                                         col.get("null_rate")==0 else "declared_not_verified")
                elif key:
                    node["key_check"] = "declared_composite_not_verified"
        try:
            configured = metrics if metrics is not None else definitions()
        except (ValueError, OSError, yaml.YAMLError, KeyError, TypeError) as exc:
            configured = {}
            self.warnings.append(f"Metric configuration: {type(exc).__name__}")
        for ident, metric in configured.items():
            if not _matches_snapshot(metric, manifest):
                continue
            try:
                _valid_metric(metric, self.tables)
                self._put("metric:"+ident, "metric", metric["name"], metric["description"], {
                    "metric_id": ident, "definition": metric, "source": "metric definition",
                    "aliases": metric.get("aliases", []),
                })
                self.metrics[ident] = metric
                self._link("metric:"+ident, "dataset:"+metric["base_table"], "computed_from")
            except (ValueError, KeyError, TypeError, sqlglot.errors.SqlglotError):
                self.warnings.append(f"Metric {ident}: incompatible with snapshot")
        selected = set(document_ids) if document_ids is not None else None
        for doc in documents:
            if doc["status"] != "ready" or (selected is not None and doc["id"] not in selected):
                continue
            self._put("document:"+doc["id"], "document", doc["filename"],
                      "Uploaded source; inspect extracted evidence for content.", {
                          "document_id": doc["id"], "sha256": doc["sha256"],
                          "pages": doc["pages"], "processing_strategy": doc["strategy"],
                          "generation":doc.get("generation",1),"active_version":doc.get("active",True),
                          "evidence_count": doc.get("evidence_count"), "source": "document store",
                      })
        for path, config in configs:
            for concept in config.get("concepts", []):
                ident = "concept:"+concept["id"]
                refs = concept.get("assets", [])
                if not set(refs).issubset(self.nodes):
                    self.warnings.append(f"{path}: unresolved assets for {ident}")
                    continue
                if ident in self.nodes:
                    self.warnings.append(f"{path}: duplicate {ident}")
                    continue
                self._put(ident, "concept", concept["title"], concept["description"], {
                    "aliases": concept.get("aliases", []), "source": path,
                })
                for ref in refs:
                    self._link(ident, ref, "describes")
            for relation in config.get("relationships", []):
                left, right = relation["from"], relation["to"]
                if (left not in self.tables or right not in self.tables or
                    not set(relation["left_columns"]).issubset(_columns(self.tables[left])) or
                    not set(relation["right_columns"]).issubset(_columns(self.tables[right]))):
                    self.warnings.append(f"{path}: unresolved join {left} → {right}")
                    continue
                detail = {k:relation[k] for k in ("cardinality","left_columns","right_columns","join_condition","note")}
                detail["status"] = "declared; query grain must be verified"
                self._link("dataset:"+left, "dataset:"+right, "declared_join", detail | {"source":path})
            # Explicit SHA-based associations only; no inferred relevance or evidence claims.
            for link in config.get("document_links", []):
                for node in self.nodes.values():
                    if node["kind"] == "document" and node["sha256"] == link["sha256"]:
                        if link["asset"] in self.nodes:
                            self._link(node["id"],link["asset"],"context_for",{
                                "note":link.get("note","Related source; read evidence before making claims."),"source":path})
                        else:self.warnings.append(f"{path}: missing linked asset {link['asset']}")

        # Published tables are immutable derivatives, not inferred graph links.
        for name, table in self.tables.items():
            if table.get("publication_id"):
                for ident in table["source_document_ids"]:
                    if "document:"+ident in self.nodes:
                        self._link("dataset:"+name,"document:"+ident,"derived_from")
                provenance=table["provenance_table"]
                if provenance!=name and provenance in self.tables:
                    self._link("dataset:"+name,"dataset:"+provenance,"field_provenance")
        # Resolve hierarchy after assets, then validate every parent; no cycles.
        groups = {}
        for path, config in configs:
            for group in config.get("domains", []):
                ident = "domain:"+group["id"]
                refs = group["assets"]
                if ident in groups or not refs or any(ref not in self.nodes or
                        self.nodes[ref]["kind"] in ("domain","knowledge","page") for ref in refs):
                    self.warnings.append(f"{path}: unresolved or duplicate domain {ident}")
                    continue
                groups[ident] = (path, group)
        for ident, (path, group) in groups.items():
            seen = {ident}
            parent = group.get("parent")
            valid = True
            while parent:
                key = "domain:"+parent
                if key in seen or key not in groups:
                    valid = False
                    break
                seen.add(key)
                parent = groups[key][1].get("parent")
            if not valid:
                self.warnings.append(f"{path}: invalid domain hierarchy {ident}")
                continue
            self._put(ident, "domain", group["title"], group["description"],
                      {"aliases":group["aliases"],"source":path,
                       "parent_id":"domain:"+group["parent"] if group.get("parent") else None})
            for ref in group["assets"]:
                self._link(ident,ref,"contains")
        for ident, node in list(self.nodes.items()):
            if node["kind"] == "domain" and node.get("parent_id") in self.nodes:
                self._link(node["parent_id"],ident,"contains")

    def attach_classifications(self, annotations, evidence_lookup):
        """Add source-backed metadata to in-scope document assets, not ranking."""
        from .extraction import evidence_parts, _ws
        for document_id, record in annotations.items():
            node = self.nodes.get("document:"+document_id)
            if not node or record["source_sha256"] != node["sha256"]:
                continue
            if record["status"] != "classified":
                continue
            try:
                ev = evidence_lookup(record["source"]["evidence_id"])
            except KeyError:
                continue
            if ev["document_id"] != document_id or ev["sha256"] != node["sha256"]:
                continue
            source=record["source"]
            content=evidence_parts([ev],True).get((ev["id"],source["representation"]))
            quote=_ws(source.get("quote") or "")
            if not content or not quote or quote not in _ws(content):
                continue
            node["classification"] = {k: record[k] for k in ("label","taxonomy_name","model","run_id","source","label_description")}
            node["description"] = f"Model-classified as {record['label']} ({record['taxonomy_name']}); inspect the supporting evidence."
            node["aliases"] = [record["label"], record["label"].replace("_"," "),record["taxonomy_name"],record.get("label_description") or ""]
            node["evidence_links"] = [evidence_reference(ev)]

    def attach_knowledge(self, records, evidence_lookup, active_ids=None):
        """Expose only records whose exact references are available in this scope."""
        for record in records:
            if record["bound_snapshot"] and record["bound_snapshot"] not in (self.snapshot_id,self.base_snapshot_id):
                continue
            if not set(record["asset_ids"]).issubset(self.nodes) or any(self.nodes[ref].get("context_excluded") for ref in record["asset_ids"]):
                continue
            links = record["evidence_links"]
            if active_ids is not None and (any(ref.startswith("document:") and ref[9:] not in active_ids for ref in record["asset_ids"]) or any(e["document_id"] not in active_ids for e in links)):
                continue
            if any("document:"+e["document_id"] not in self.nodes or self.nodes["document:"+e["document_id"]].get("context_excluded") for e in links):
                continue
            try:
                # Ready sources are immutable; also verify the stored evidence still resolves.
                if any(not same_evidence(evidence_lookup(e["id"]), e) for e in links):
                    continue
            except KeyError:
                continue
            ident = "knowledge:"+record["id"]
            self._put(ident, "knowledge", record["title"], record["description"], {
                "aliases":record["aliases"], "source":"Workspace knowledge (user-authored)",
                "evidence_links":links, "bound_snapshot":record["bound_snapshot"],
                "revision":record["revision"], "updated_at":record["updated_at"],
            })
            refs = set(record["asset_ids"]) | {"document:"+e["document_id"] for e in links}
            for ref in sorted(refs):
                self._link(ident,ref,"context_for")

    def _put(self, ident, kind, title, description, extra):
        self.nodes[ident] = {
            "id":ident,"kind":kind,"title":title,"description":description,"aliases":[],
            **extra,
        }

    def _link(self, left, right, kind, detail=None):
        link = {"from":left,"to":right,"kind":kind,**(detail or {})}
        key = json.dumps(link, sort_keys=True, ensure_ascii=False)
        if key not in self._relationship_keys:
            self._relationship_keys.add(key)
            self.relationships.append(link)

    def _summary(self, node):
        return {k:node[k] for k in ("id","kind","title","description","aliases","source","trust","context_excluded","domain_id") if k in node}

    def lookup(self, query="", kind=None, limit=10, offset=0, *, eligible_ids=None):
        if kind is not None and kind not in KINDS:
            raise ValueError("Unknown ontology asset type")
        if len(query)>500 or not 1<=limit<=100 or offset<0:
            raise ValueError("Invalid catalog search")
        nodes = {i:n for i,n in self.nodes.items() if (eligible_ids is None or i in eligible_ids) and (kind is None or n["kind"] == kind)}
        if query.strip():
            # This is independent metadata lookup. It never runs on document text
            # or changes the evidence retrieval corpus/ranking.
            values = [(i,normalize(" ".join([n["title"],i,n["description"],*n["aliases"],n.get("concept_key",""),n.get("body","")]))) for i,n in nodes.items()]
            with closing(sqlite3.connect(":memory:")) as db:
                ranked = bm25(db, values, query)
            ids = [i for i,_ in ranked]
        else:
            ids = sorted(nodes,key=lambda i:(nodes[i]["kind"],nodes[i]["title"].casefold(),i))
        return {"results":[self._summary(nodes[i]) for i in ids[offset:offset+limit]],
                "total":len(ids),"offset":offset,"snapshot_id":self.snapshot_id}

    def get(self, ident, *, tool_view=False):
        node = self.nodes.get(ident)
        if node is None:
            raise ValueError("Unknown ontology asset")
        links = [r for r in self.relationships if ident in (r["from"],r["to"])]
        related = sorted({r["from"] if r["to"]==ident else r["to"] for r in links})
        item = dict(node)
        if tool_view and node["kind"] == "dataset":
            # Preserve every column name and type, bound sampled values only.
            item["columns"] = [
                {**{k:v for k,v in col.items() if k != "values"},
                 "values": [str(v)[:120] for v in col.get("values",[])[:8]],
                 "values_complete": bool(col.get("values_complete")) and len(col.get("values",[]))<=8}
                for col in node["columns"]
            ]
        # Give the model linked IDs/titles, not every neighbor's full definition.
        # A separate explicit get is required to cite a related asset.
        related_assets=[({k:self.nodes[i][k] for k in ("id","kind","title")}
                         if tool_view else self._summary(self.nodes[i])) for i in related]
        return item | {"relationships":links,"related_assets":related_assets,
                       "snapshot_id":self.snapshot_id}

    def metric(self, ident):
        if ident not in self.metrics:
            raise ValueError("Metric is not defined for the active snapshot")
        return self.metrics[ident]


def evidence_reference(ev):
    return {k:ev[k] for k in ("id","document_id","sha256","filename","page_num","element_type","bbox")}


def same_evidence(ev, reference):
    return evidence_reference(ev) == reference


def knowledge_record(request, catalog, evidence_lookup):
    for ref in request.asset_ids:
        if ref not in catalog.nodes or catalog.nodes[ref]["kind"] in ("knowledge","page","snippet"):
            raise ValueError("Link an existing dataset, metric, concept, domain or document")
    links=[]
    for ident in request.evidence_ids:
        try:
            ev=evidence_lookup(ident)
        except KeyError as exc:
            raise ValueError("Unknown source evidence") from exc
        if "document:"+ev["document_id"] not in catalog.nodes:
            raise ValueError("Source document is not ready")
        links.append(evidence_reference(ev))
    structured=any(catalog.nodes[ref]["kind"] in ("dataset","metric","concept") for ref in request.asset_ids)
    if structured and not catalog.snapshot_id:
        raise ValueError("Structured context requires an active snapshot")
    return request.model_dump() | {"evidence_links":links,
        "bound_snapshot":catalog.base_snapshot_id if structured else None}
