"""Versioned local modeled knowledge. Drafts never replace a published revision."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import Field

from .documents import dump, now, uid
from .ontology import KnowledgeInput, knowledge_record, same_evidence

PAGE_STATES = ("draft", "published", "certified", "archived")


class PageInput(KnowledgeInput):
    domain_id: str = Field(pattern=r"^domain:[a-zA-Z0-9_-]{1,80}$")
    concept_key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,119}$")


def page_record(request, catalog, evidence_lookup):
    if request.domain_id not in catalog.nodes:
        raise ValueError("Choose an existing domain")
    return knowledge_record(request, catalog, evidence_lookup)


def available(record, catalog, evidence_lookup):
    """Scope and exact source binding are gates, not ranking signals."""
    bound = record.get("bound_snapshot")
    if bound and bound not in (catalog.snapshot_id, catalog.base_snapshot_id):
        return False
    if record.get("domain_id") and record["domain_id"] not in catalog.nodes:
        return False
    if not set(record.get("asset_ids", [])).issubset(catalog.nodes):
        return False
    try:
        return all("document:"+e["document_id"] in catalog.nodes
                   and same_evidence(evidence_lookup(e["id"]), e)
                   for e in record.get("evidence_links", []))
    except KeyError:
        return False


class KnowledgeStore:
    def __init__(self, workspace):
        self.workspace = workspace
        with workspace.db(True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ontology_page_heads(
                id TEXT PRIMARY KEY, revision INTEGER NOT NULL, effective INTEGER)""")
            db.execute("""CREATE TABLE IF NOT EXISTS ontology_page_versions(
                id TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL,
                data TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(id,revision))""")

    @staticmethod
    def _row(row):
        return json.loads(row["data"]) | {k: row[k] for k in ("id","revision","state","created_at")}

    def _write(self, db, ident, revision, status, data):
        stamp = now()
        db.execute("INSERT INTO ontology_page_versions VALUES(?,?,?,?,?)",
                   (ident, revision, status, dump(data), stamp))
        return data | {"id":ident, "revision":revision, "state":status, "created_at":stamp}

    def create_page(self, data):
        ident = uid()
        with self.workspace.db(True) as db:
            db.execute("INSERT INTO ontology_page_heads VALUES(?,1,NULL)", (ident,))
            return self._write(db, ident, 1, "draft", data)

    def edit_page(self, ident, revision, data):
        with self.workspace.db(True) as db:
            head = db.execute("SELECT * FROM ontology_page_heads WHERE id=?", (ident,)).fetchone()
            if not head or head["revision"] != revision:
                raise ValueError("Page revision changed; refresh")
            db.execute("UPDATE ontology_page_heads SET revision=? WHERE id=?", (revision+1, ident))
            return self._write(db, ident, revision+1, "draft", data)

    def transition(self, ident, revision, action: Literal["publish","certify","archive"]):
        with self.workspace.db(True) as db:
            head = db.execute("SELECT * FROM ontology_page_heads WHERE id=?", (ident,)).fetchone()
            if not head or head["revision"] != revision:
                raise ValueError("Page revision changed; refresh")
            old = db.execute("SELECT * FROM ontology_page_versions WHERE id=? AND revision=?",
                             (ident, revision)).fetchone()
            allowed = {"publish":("draft","published"), "certify":("published",), "archive":("draft","published","certified")}
            if action not in allowed or old["state"] not in allowed[action]:
                raise ValueError("Invalid page transition")
            status = {"publish":"published", "certify":"certified", "archive":"archived"}[action]
            rev = revision+1
            db.execute("UPDATE ontology_page_heads SET revision=?,effective=? WHERE id=?",
                       (rev, None if action=="archive" else rev, ident))
            return self._write(db, ident, rev, status, json.loads(old["data"]))

    def pages(self, effective=False):
        join = "effective" if effective else "revision"
        with self.workspace.db() as db:
            rows = db.execute(f"""SELECT v.*,h.effective FROM ontology_page_versions v
                JOIN ontology_page_heads h ON v.id=h.id AND v.revision=h.{join}
                ORDER BY v.created_at DESC,v.id""")
            return [self._row(r) | {"effective_revision":r["effective"]} for r in rows]

    def page_history(self, ident):
        with self.workspace.db() as db:
            return [self._row(r) for r in db.execute(
                "SELECT * FROM ontology_page_versions WHERE id=? ORDER BY revision DESC", (ident,))]


def attach_pages(catalog, records, evidence_lookup):
    for page in records:
        if not available(page, catalog, evidence_lookup):
            continue
        ident = "page:"+page["id"]
        catalog._put(ident, "page", page["title"], page["description"], {
            "aliases":page["aliases"], "source":"Modeled Page", "domain_id":page["domain_id"],
            "concept_key":page["concept_key"], "state":page["state"], "revision":page["revision"],
            "evidence_links":page["evidence_links"], "bound_snapshot":page["bound_snapshot"],
        })
        catalog._link(page["domain_id"], ident, "contains")
        refs = set(page["asset_ids"]) | {"document:"+e["document_id"] for e in page["evidence_links"]}
        for ref in sorted(refs):
            catalog._link(ident, ref, "context_for")
