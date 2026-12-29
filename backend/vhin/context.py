"""Vhin's shared, versioned context store. Only the ontology service writes it."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import re
import sqlite3
import time
import unicodedata
import uuid
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field, field_validator

Mode = Literal["keyword_strict", "hybrid_text", "multimodal_hybrid", "hybrid_authority", "multimodal_ontorank"]
EdgeKind = Literal["defined_by", "computed_from", "joins_to", "supersedes", "supported_by", "related_to"]
MODES = {"keyword_strict", "hybrid_text", "multimodal_hybrid", "hybrid_authority", "multimodal_ontorank"}
MODAL = {"multimodal_hybrid", "multimodal_ontorank"}
AUTHORITY = {"hybrid_authority", "multimodal_ontorank"}
ID = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")
TABLE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*){0,2}$")
MAX_ITEMS = 10000


def uid() -> str:
    return uuid.uuid4().hex


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def normalize(text: str) -> str:
    # Keep exact identifiers as well as split aliases used for retrieval.
    text = unicodedata.normalize("NFKC", text)
    words = re.findall(r"[^\W]+", text, flags=re.UNICODE)
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text).replace("_", " ")
    return " ".join([*(w.casefold() for w in words), *(w.casefold() for w in re.findall(r"[^\W]+", split))])


def canonical_concept(value: str) -> str:
    """Normalize identifier spelling without inferring semantic equivalence."""
    return re.sub(r"[^\w]+|_+","-",unicodedata.normalize("NFKC",value).casefold()).strip("-")

def tokens(text: str) -> list[str]:
    return list(dict.fromkeys(normalize(text).split()))[:32]



# Query-personalized diffusion over typed, certified relationships. Restart
# probability keeps the walk anchored to lexical/dense evidence.
EDGE_WEIGHTS={"defined_by":1.0,"computed_from":1.0,"supported_by":0.9,"joins_to":0.8,"related_to":0.5,"supersedes":0.4}

def personalized_rank(eligible, edges, seeds, alpha=0.72, iterations=24):
    adjacency={}
    for e in edges:
        a,b=e["source_id"],e["target_id"]
        if a not in eligible or b not in eligible:continue
        weight=EDGE_WEIGHTS.get(e["kind"],0.0)
        if weight:
            adjacency.setdefault(a,[]).append((b,weight))
            adjacency.setdefault(b,[]).append((a,weight))
    total=sum(seeds.values())
    if not total:return {},adjacency
    restart={i:v/total for i,v in seeds.items()}
    rank=restart.copy()
    for _ in range(iterations):
        nxt={i:(1-alpha)*v for i,v in restart.items()};dangling=0.0
        for i,v in rank.items():
            neighbors=adjacency.get(i,[])
            if not neighbors:dangling+=alpha*v;continue
            mass=alpha*v/sum(w for _,w in neighbors)
            for j,w in neighbors:nxt[j]=nxt.get(j,0.0)+mass*w
        for i,v in restart.items():nxt[i]=nxt.get(i,0.0)+dangling*v
        rank=nxt
    return rank,adjacency

class Scope(BaseModel):
    """Agent-level scope, not authentication; enforced before candidate ranking."""
    domains: list[str] = Field(default_factory=list, max_length=32)
    datasets: list[str] = Field(default_factory=list, max_length=64)


class KnowledgeDraft(BaseModel):
    domain_id: str
    title: str = Field(min_length=1, max_length=200)
    concept_key: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=16000)
    kind: Literal["page", "snippet"] = "page"
    source_kind: Literal["modeled", "extracted", "feedback"] = "modeled"
    synonyms: list[str] = Field(default_factory=list, max_length=30)
    assets: list[str] = Field(default_factory=list, max_length=30)
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    source_ref: str = Field(default="", max_length=500)
    source_version: str = Field(default="", max_length=150)
    supersedes_id: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None

    @field_validator("concept_key")
    @classmethod
    def concept_identity(cls,value):
        value=canonical_concept(value)
        if not value or len(value)>160:raise ValueError("Invalid concept key")
        return value

    @field_validator("assets")
    @classmethod
    def valid_assets(cls, value):
        if any(not TABLE.fullmatch(x) for x in value):
            raise ValueError("Assets must be registered table identifiers")
        return sorted(set(value))

    @field_validator("valid_from", "valid_to")
    @classmethod
    def dates(cls, v):
        if v is not None:
            return datetime.strptime(v, "%Y-%m-%d").date().isoformat()
        return v


SCHEMA = """
CREATE TABLE IF NOT EXISTS domains(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS items(
 id TEXT PRIMARY KEY, domain_id TEXT NOT NULL REFERENCES domains(id),
 kind TEXT NOT NULL CHECK(kind IN ('page','snippet')),
 concept_key TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
 source_kind TEXT NOT NULL CHECK(source_kind IN ('modeled','extracted','feedback')),
 status TEXT NOT NULL CHECK(status IN ('draft','certified','deprecated','rejected')),
 synonyms TEXT NOT NULL, assets TEXT NOT NULL, source_ref TEXT NOT NULL, source_version TEXT NOT NULL,
 version INTEGER NOT NULL, supersedes_id TEXT REFERENCES items(id),
 valid_from TEXT, valid_to TEXT, created_at TEXT NOT NULL, reviewed_at TEXT,
 UNIQUE(domain_id,concept_key,version)
);
CREATE INDEX IF NOT EXISTS item_scope ON items(domain_id,status,concept_key);
-- Additive migration: legacy items retain their review status. Automatically
-- learned snippets have a separate lifecycle, never masquerade as certified.
CREATE TABLE IF NOT EXISTS snippet_sources(
 item_id TEXT PRIMARY KEY REFERENCES items(id), source_key TEXT NOT NULL,
 source_version TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
 snapshot TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS snippet_source_key ON snippet_sources(source_key,active);
CREATE VIEW IF NOT EXISTS knowledge_items AS
 SELECT i.*, CASE WHEN s.item_id IS NULL THEN i.status WHEN s.active=1 THEN 'learned' ELSE 'stale' END AS effective_status,
 s.source_key AS observed_source_key, s.snapshot AS observed_snapshot
 FROM items i LEFT JOIN snippet_sources s ON s.item_id=i.id;
CREATE TABLE IF NOT EXISTS domain_parents(
 domain_id TEXT PRIMARY KEY REFERENCES domains(id), parent_id TEXT NOT NULL REFERENCES domains(id),
 CHECK(domain_id<>parent_id)
);
CREATE TABLE IF NOT EXISTS learning_events(
 fingerprint TEXT PRIMARY KEY, payload TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('queued','running','done','failed')),
 attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 error TEXT, proposal_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS edges(
 id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES items(id),
 target_id TEXT NOT NULL REFERENCES items(id), kind TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('draft','certified','deprecated')),
 UNIQUE(source_id,target_id,kind), CHECK(source_id<>target_id)
);
CREATE TABLE IF NOT EXISTS documents(
 id TEXT PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
 mime TEXT NOT NULL, domain_id TEXT NOT NULL REFERENCES domains(id),
 status TEXT NOT NULL, pages INTEGER NOT NULL DEFAULT 0, error TEXT,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS document_processing(
 document_id TEXT PRIMARY KEY REFERENCES documents(id), summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
 status TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
 stage TEXT NOT NULL, error TEXT, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
 page_num INTEGER NOT NULL, element_type TEXT NOT NULL,
 bbox TEXT NOT NULL, page_width INTEGER NOT NULL, page_height INTEGER NOT NULL,
 page_image_path TEXT NOT NULL, crop_image_path TEXT, raw_text TEXT NOT NULL,
 table_html TEXT, table_markdown TEXT, summary TEXT, vision_enriched INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS item_evidence(
 item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 evidence_id TEXT NOT NULL REFERENCES evidence(id), PRIMARY KEY(item_id,evidence_id)
);
CREATE TABLE IF NOT EXISTS embeddings(
 item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE, variant TEXT NOT NULL,
 model TEXT NOT NULL, dim INTEGER NOT NULL, text_hash TEXT NOT NULL,
 vector BLOB NOT NULL, PRIMARY KEY(item_id,variant,model)
);
CREATE TABLE IF NOT EXISTS visual_pages(
 item_id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
 document_id TEXT NOT NULL REFERENCES documents(id), page_num INTEGER NOT NULL,
 asset_path TEXT NOT NULL, evidence_id TEXT NOT NULL REFERENCES evidence(id),
 UNIQUE(document_id,page_num)
);
CREATE TABLE IF NOT EXISTS visual_embeddings(
 item_id TEXT NOT NULL REFERENCES visual_pages(item_id) ON DELETE CASCADE,
 model TEXT NOT NULL, asset_sha TEXT NOT NULL, tokens INTEGER NOT NULL,
 dim INTEGER NOT NULL, vectors BLOB NOT NULL, PRIMARY KEY(item_id,model)
);
CREATE TABLE IF NOT EXISTS feedback(
 id TEXT PRIMARY KEY, session_id TEXT NOT NULL, turn_id TEXT NOT NULL,
 verdict TEXT NOT NULL CHECK(verdict IN ('up','down')), used_ids TEXT NOT NULL,
 correction TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(session_id,turn_id)
);
CREATE TABLE IF NOT EXISTS learned_sources(
 fingerprint TEXT PRIMARY KEY, kind TEXT NOT NULL, domain_id TEXT NOT NULL REFERENCES domains(id),
 assets TEXT NOT NULL, source_ref TEXT NOT NULL, snapshot TEXT NOT NULL, source_text TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learned_proposals(
 fingerprint TEXT NOT NULL REFERENCES learned_sources(fingerprint),
 item_id TEXT PRIMARY KEY REFERENCES items(id), quote TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS retrieval_runs(
 id TEXT PRIMARY KEY, scope TEXT NOT NULL, mode TEXT NOT NULL, effective_mode TEXT NOT NULL,
 query_hash TEXT NOT NULL, returned_ids TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turn_usage(
 session_id TEXT NOT NULL, turn_id TEXT NOT NULL, scope TEXT NOT NULL,
 search_ids TEXT NOT NULL, used_ids TEXT NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY(session_id,turn_id)
);
CREATE INDEX IF NOT EXISTS usage_time ON turn_usage(created_at);
CREATE TABLE IF NOT EXISTS column_profiles(
 snapshot_id TEXT NOT NULL, table_name TEXT NOT NULL, column_name TEXT NOT NULL,
 profile TEXT NOT NULL, PRIMARY KEY(snapshot_id,table_name,column_name)
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts_raw USING fts5(item_id UNINDEXED, content, tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS fts_text USING fts5(item_id UNINDEXED, content, tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS fts_media USING fts5(item_id UNINDEXED, content, tokenize='unicode61 remove_diacritics 2');
"""


class ContextStore:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        db.create_function("canonical_concept",1,canonical_concept,deterministic=True)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=8000")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    def domain(self, ident, name, description="", parent_id=None):
        if not ID.fullmatch(ident) or not name.strip():
            raise ValueError("Invalid domain")
        with self.connect(True) as db:
            db.execute("INSERT INTO domains VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,description=excluded.description",
                       (ident, name[:200], description[:2000]))
            # A domain hierarchy is organizational, never an implicit grant.
            if parent_id:
                if not db.execute("SELECT 1 FROM domains WHERE id=?", (parent_id,)).fetchone():
                    raise ValueError("Unknown parent domain")
                current=parent_id
                while current:
                    if current==ident: raise ValueError("Domain hierarchy cannot contain a cycle")
                    row=db.execute("SELECT parent_id FROM domain_parents WHERE domain_id=?", (current,)).fetchone()
                    current=row[0] if row else None
                db.execute("INSERT INTO domain_parents VALUES(?,?) ON CONFLICT(domain_id) DO UPDATE SET parent_id=excluded.parent_id",(ident,parent_id))
            else: db.execute("DELETE FROM domain_parents WHERE domain_id=?", (ident,))

    def domains(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT d.*,p.parent_id FROM domains d LEFT JOIN domain_parents p ON d.id=p.domain_id ORDER BY d.name")]

    @staticmethod
    def _item(row):
        result = dict(row)
        result["assets"] = json.loads(result["assets"])
        result["synonyms"] = json.loads(result["synonyms"])
        result["concept_key"]=canonical_concept(result["concept_key"])
        if "effective_status" in result: result["status"]=result.pop("effective_status")
        return result

    def _document_text(self, db, item):
        item = self._item(item) if not isinstance(item["assets"], list) else item
        raw = item["title"] + " " + item["body"]
        text = raw + " " + " ".join(item["synonyms"] + item["assets"])
        evidence = db.execute("SELECT table_markdown,summary FROM evidence JOIN item_evidence ON evidence.id=item_evidence.evidence_id WHERE item_id=?", (item["id"],))
        media = text + " " + " ".join(((e["table_markdown"] or "") + " " + (e["summary"] or ""))[:6000] for e in evidence)
        return {"raw":raw, "text":text, "media":media}

    def _index(self, db, ident):
        # Page anchors stand for pixels, not semantic text. Never inject them
        # into BM25/dense-text ablations or metadata-only search.
        if db.execute("""SELECT 1 FROM item_evidence ie JOIN evidence e ON ie.evidence_id=e.id
            JOIN items i ON i.id=ie.item_id WHERE ie.item_id=? AND i.kind='snippet'
            AND e.element_type='page_image'""",(ident,)).fetchone():
            return
        item = db.execute("SELECT * FROM items WHERE id=?", (ident,)).fetchone()
        for variant, text in self._document_text(db, item).items():
            table = "fts_" + variant
            db.execute(f"DELETE FROM {table} WHERE item_id=?", (ident,))
            db.execute(f"INSERT INTO {table}(item_id,content) VALUES(?,?)", (ident, normalize(text)))

    def _create(self, db, draft: KnowledgeDraft, ident=None):
        if not db.execute("SELECT 1 FROM domains WHERE id=?",(draft.domain_id,)).fetchone():
            raise ValueError("Unknown knowledge domain")
        if draft.valid_from and draft.valid_to and draft.valid_from >= draft.valid_to:
            raise ValueError("Validity end must follow start")
        if draft.supersedes_id:
            prior = db.execute("SELECT * FROM items WHERE id=?", (draft.supersedes_id,)).fetchone()
            if not prior or prior["domain_id"] != draft.domain_id or canonical_concept(prior["concept_key"]) != draft.concept_key:
                raise ValueError("A version must supersede the same domain and concept")
        if db.execute("SELECT COUNT(*) FROM items").fetchone()[0] >= MAX_ITEMS:
            raise ValueError("Local context corpus limit reached")
        ident = ident or uid()
        version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM items WHERE domain_id=? AND canonical_concept(concept_key)=?",
                             (draft.domain_id,draft.concept_key)).fetchone()[0]
        db.execute("""INSERT INTO items(id,domain_id,kind,concept_key,title,body,source_kind,status,synonyms,assets,source_ref,source_version,version,supersedes_id,valid_from,valid_to,created_at)
                      VALUES(?,?,?,?,?,?,?,'draft',?,?,?,?,?,?,?,?,?)""",
                   (ident,draft.domain_id,draft.kind,draft.concept_key,draft.title,draft.body,draft.source_kind,dump(draft.synonyms),dump(draft.assets),
                    draft.source_ref,draft.source_version,version,draft.supersedes_id,draft.valid_from,draft.valid_to,now()))
        for evidence_id in set(draft.evidence_ids):
            ev = db.execute("SELECT d.domain_id FROM evidence e JOIN documents d ON d.id=e.document_id WHERE e.id=?", (evidence_id,)).fetchone()
            if not ev or ev["domain_id"] != draft.domain_id:
                raise ValueError("Evidence must belong to the same domain")
            db.execute("INSERT INTO item_evidence VALUES(?,?)", (ident,evidence_id))
        self._index(db,ident)
        return ident

    def _learned(self, db, draft: KnowledgeDraft, source_key, source_version, active=True, snapshot="", *, ident=None):
        if draft.kind!="snippet" or draft.source_kind!="extracted":
            raise ValueError("Learned knowledge must be a source-derived snippet")
        ident=self._create(db,draft,ident)
        db.execute("INSERT INTO snippet_sources VALUES(?,?,?,?,?,?)",(ident,source_key,source_version,int(active),snapshot,now()))
        return ident

    def promote(self, ident, concept_key=None, supersedes_id=None):
        # Copy evidence, not authority. The source snippet remains immutable.
        with self.connect(True) as db:
            row=db.execute("SELECT * FROM knowledge_items WHERE id=?",(ident,)).fetchone()
            if not row or row["effective_status"]!="learned": raise ValueError("Only active learned snippets can be promoted")
            item=self._item(row)
            existing=db.execute("SELECT id FROM items WHERE kind='page' AND status IN ('draft','certified') AND source_ref=?",(f"snippet:{ident}",)).fetchone()
            if existing:
                new=existing[0]
                old=db.execute("SELECT concept_key,supersedes_id FROM items WHERE id=?",(new,)).fetchone()
                if concept_key is not None and canonical_concept(old["concept_key"])!=canonical_concept(concept_key) or supersedes_id is not None and old["supersedes_id"]!=supersedes_id:
                    raise ValueError("A Page has already been promoted from this snippet")
            else:
                ev=[r[0] for r in db.execute("SELECT evidence_id FROM item_evidence WHERE item_id=?",(ident,))]
                new=self._create(db,KnowledgeDraft(domain_id=item["domain_id"],title=item["title"],body=item["body"],concept_key=concept_key or item["concept_key"],assets=item["assets"],synonyms=item["synonyms"],evidence_ids=ev,source_ref=f"snippet:{ident}",source_version=item["source_version"],supersedes_id=supersedes_id))
                db.execute("INSERT INTO edges VALUES(?,?,?,'supported_by','draft')",(uid(),new,ident))
        return self.get(new)

    def create(self, draft: KnowledgeDraft):
        with self.connect(True) as db:
            ident = self._create(db,draft)
        return self.get(ident)

    def review(self, ident, action, title=None, body=None, assets=None, synonyms=None):
        if action not in {"certify","deprecate","reject"}:
            raise ValueError("Unknown review action")
        with self.connect(True) as db:
            row = db.execute("SELECT * FROM items WHERE id=?", (ident,)).fetchone()
            if not row:
                raise KeyError(ident)
            if db.execute("SELECT 1 FROM snippet_sources WHERE item_id=?",(ident,)).fetchone():
                raise ValueError("Learned snippets are source-managed; promote to a Page instead")
            state = row["status"]
            if action == "deprecate" and state != "certified" or action in {"certify","reject"} and state != "draft":
                raise ValueError("Invalid review transition")
            if state == "draft":
                changes = {"title": title, "body": body, "assets": dump(assets) if assets is not None else None,
                           "synonyms": dump(synonyms) if synonyms is not None else None}
                for field,value in changes.items():
                    if value is not None:
                        if not value.strip() or len(value)>16000: raise ValueError("Invalid draft field")
                        if field=="assets" and any(not TABLE.fullmatch(x) for x in assets): raise ValueError("Invalid asset")
                        db.execute(f"UPDATE items SET {field}=? WHERE id=?", (value,ident))
                self._index(db,ident)
                db.execute("DELETE FROM embeddings WHERE item_id=?", (ident,))
            today=datetime.now(timezone.utc).date().isoformat()
            if action=="certify":
                effective=row["valid_from"] or today
                if row["valid_to"] and effective>=row["valid_to"]:
                    raise ValueError("Certification requires a nonempty validity interval")
                db.execute("UPDATE items SET valid_from=? WHERE id=?",(effective,ident))
                if row["supersedes_id"]:
                    prior=db.execute("SELECT * FROM items WHERE id=?",(row["supersedes_id"],)).fetchone()
                    if not prior or prior["status"]!="certified":
                        raise ValueError("Superseded item must still be certified")
                    prior_start=prior["valid_from"] or (prior["reviewed_at"] or prior["created_at"])[:10]
                    if effective<prior_start:
                        raise ValueError("Replacement cannot precede the previous validity start")
                    end=min(prior["valid_to"],effective) if prior["valid_to"] else effective
                    db.execute("UPDATE items SET valid_from=?,valid_to=?,status=? WHERE id=?",(prior_start,end,"certified" if effective>today else "deprecated",row["supersedes_id"]))
                    db.execute("INSERT INTO edges VALUES(?,?,?,'supersedes','certified')",(uid(),ident,row["supersedes_id"]))
            elif action=="deprecate":
                start=row["valid_from"] or (row["reviewed_at"] or row["created_at"])[:10]
                end=min(row["valid_to"],today) if row["valid_to"] else today
                db.execute("UPDATE items SET valid_from=?,valid_to=? WHERE id=?",(start,end,ident))
            db.execute("UPDATE items SET status=?,reviewed_at=? WHERE id=?",({"certify":"certified","deprecate":"deprecated","reject":"rejected"}[action],now(),ident))
            if action=="certify":
                db.execute("UPDATE edges SET status='certified' WHERE source_id=? AND kind='supported_by' AND status='draft' AND target_id IN (SELECT item_id FROM snippet_sources WHERE active=1)",(ident,))
        return self.get(ident)

    @staticmethod
    def visible(item, scope: Scope | None, include_drafts=False, include_deprecated=False, as_of=None):
        status=item["status"]
        if status=="rejected" or status=="draft" and not include_drafts:return False
        if scope is not None and (item["domain_id"] not in scope.domains or not set(item["assets"]).issubset(scope.datasets)):
            return False
        date=as_of or datetime.now(timezone.utc).date().isoformat()
        if as_of:
            # A dated retired Page was active during its recorded interval.
            # Undated legacy deprecations cannot be reconstructed historically.
            if status=="stale" or status=="deprecated" and not item["valid_to"]:return False
            start=item["valid_from"] or (item.get("reviewed_at") or item["created_at"])[:10]
            return start<=date and (not item["valid_to"] or date<item["valid_to"])
        if status in {"deprecated","stale"}:return include_deprecated
        if item["valid_from"] and item["valid_from"]>date:return False
        if item["valid_to"] and date>=item["valid_to"]:return include_deprecated
        return True

    @staticmethod
    def source_stale(db,ident):
        # A curated Page remains certified; surface invalidated supporting
        # observations instead of silently treating its evidence as current.
        return bool(db.execute("""SELECT 1 FROM edges e JOIN snippet_sources s ON s.item_id=e.target_id
                    WHERE e.source_id=? AND e.kind='supported_by' AND e.status='certified' AND s.active=0
                    UNION SELECT 1 FROM item_evidence a JOIN item_evidence b USING(evidence_id)
                    JOIN snippet_sources s ON b.item_id=s.item_id WHERE a.item_id=? AND s.active=0 LIMIT 1""",(ident,ident)).fetchone())

    def _evidence(self, db, ident):
        return [dict(r) | {"bbox":json.loads(r["bbox"]), "vision_enriched": bool(r["vision_enriched"])}
                for r in db.execute("""SELECT e.*,d.filename FROM evidence e JOIN item_evidence i ON e.id=i.evidence_id
                 JOIN documents d ON e.document_id=d.id WHERE i.item_id=? ORDER BY e.page_num""",(ident,))]

    def get(self, ident, scope: Scope | None=None, include_drafts=True, include_deprecated=True):
        with self.connect() as db:
            row=db.execute("SELECT * FROM knowledge_items WHERE id=?",(ident,)).fetchone()
            if not row: raise KeyError(ident)
            item=self._item(row)
            if scope is not None and not self.visible(item,scope,include_drafts,include_deprecated):
                raise KeyError(ident)
            peers=[self._item(r) for r in db.execute("SELECT * FROM knowledge_items WHERE domain_id=? AND canonical_concept(concept_key)=? AND kind='page' AND effective_status='certified' ORDER BY id",(item["domain_id"],item["concept_key"]))]
            active=[p["id"] for p in peers if self.visible(p,scope)]
            item["conflicts"]=[{"domain_id":item["domain_id"],"concept_key":item["concept_key"],"item_ids":active}] if len(active)>1 else []
            item["evidence"]=self._evidence(db,ident)
            item["source_stale"]=self.source_stale(db,ident)
            learned=db.execute("SELECT s.kind,s.source_ref,s.snapshot,s.source_text,s.fingerprint,p.quote FROM learned_sources s JOIN learned_proposals p USING(fingerprint) WHERE p.item_id=?",(ident,)).fetchone()
            if learned:item["learning_source"]=dict(learned)
            item["edges"]=[]
            for e in db.execute("SELECT * FROM edges WHERE (source_id=? OR target_id=?) AND status='certified'",(ident,ident)):
                other=e["target_id"] if e["source_id"]==ident else e["source_id"]
                related=db.execute("SELECT * FROM knowledge_items WHERE id=?",(other,)).fetchone()
                if related and self.visible(self._item(related),scope,include_drafts,include_deprecated):
                    item["edges"].append(dict(e))
            return item

    def list_items(self, status=None):
        with self.connect() as db:
            return [self._item(r) for r in db.execute("SELECT * FROM knowledge_items WHERE (? IS NULL OR effective_status=?) ORDER BY created_at DESC",(status,status))]

    def edge(self, source, target, kind: EdgeKind, certify=False):
        if kind not in {"defined_by","computed_from","joins_to","supersedes","supported_by","related_to"}:
            raise ValueError("Unknown relation")
        if kind=="supersedes": raise ValueError("Supersedes edges are created by version review")
        with self.connect(True) as db:
            nodes=list(db.execute("SELECT id,status FROM items WHERE id IN (?,?)",(source,target)))
            if len(nodes)!=2 or certify and any(n["status"]!="certified" for n in nodes):
                raise ValueError("Certified edges require two certified items")
            db.execute("INSERT INTO edges VALUES(?,?,?,?,?) ON CONFLICT(source_id,target_id,kind) DO UPDATE SET status=excluded.status",
                       (uid(),source,target,kind,"certified" if certify else "draft"))

    def feedback(self, session_id, turn_id, verdict, used_ids, correction=""):
        if verdict not in {"up","down"} or len(correction)>4000: raise ValueError("Invalid feedback")
        with self.connect(True) as db:
            db.execute("""INSERT INTO feedback VALUES(?,?,?,?,?,?,?)
              ON CONFLICT(session_id,turn_id) DO UPDATE SET verdict=excluded.verdict,used_ids=excluded.used_ids,
              correction=excluded.correction,created_at=excluded.created_at""",
              (uid(),session_id,turn_id,verdict,dump(sorted(set(used_ids))),correction,now()))

    def record_search(self, query, scope, result):
        ident=uid()
        with self.connect(True) as db:
            db.execute("INSERT INTO retrieval_runs VALUES(?,?,?,?,?,?,?)",(ident,dump(scope.model_dump()),result["mode"],result["effective_mode"],
                hashlib.sha256(query.encode()).hexdigest(),dump([r["id"] for r in result["results"]]),now()))
        return ident

    def record_usage(self, session_id, turn_id, scope, search_ids, used_ids):
        # Record valid *current* knowledge only, and bind reported searches to
        # this scope. This is application telemetry, not proof of answer truth.
        if not session_id or not turn_id or len(session_id)>200 or len(turn_id)>200 or len(search_ids)>20 or len(used_ids)>100:
            raise ValueError("Invalid usage report")
        with self.connect(True) as db:
            current=[]
            for ident in sorted(set(used_ids)):
                row=db.execute("SELECT * FROM knowledge_items WHERE id=?",(ident,)).fetchone()
                if row and self.visible(self._item(row),scope):current.append(ident)
            searches=[]
            for ident in sorted(set(search_ids)):
                row=db.execute("SELECT scope FROM retrieval_runs WHERE id=?",(ident,)).fetchone()
                if row:
                    other=Scope.model_validate_json(row["scope"])
                    if set(other.domains)==set(scope.domains) and set(other.datasets)==set(scope.datasets):searches.append(ident)
            db.execute("INSERT OR IGNORE INTO turn_usage VALUES(?,?,?,?,?,?)",(session_id,turn_id,dump(scope.model_dump()),dump(searches),dump(current),now()))
        return {"saved":True,"used_ids":current}

    def usage_overview(self):
        # Owner-only operations view; raw question text is deliberately not retained.
        with self.connect() as db:
            searches=[dict(r) for r in db.execute("SELECT * FROM retrieval_runs ORDER BY created_at DESC LIMIT 10000")]
            turns=[dict(r) for r in db.execute("SELECT * FROM turn_usage ORDER BY created_at DESC LIMIT 10000")]
            items={r["id"]:self._item(r) for r in db.execute("SELECT * FROM knowledge_items")}
            groups={}
            for i in items.values():
                if i["kind"]=="page" and i["status"]=="certified" and self.visible(i,None):
                    groups.setdefault((i["domain_id"],i["concept_key"]),[]).append(i["id"])
            conflicts=[{"domain_id":domain,"concept_key":concept,"item_ids":sorted(ids)} for (domain,concept),ids in sorted(groups.items()) if len(ids)>1]
            counts={}
            for r in turns:
                for ident in set(json.loads(r["used_ids"])):counts[ident]=counts.get(ident,0)+1
            top=[{"id":i,"title":items[i]["title"],"domain_id":items[i]["domain_id"],"status":items[i]["status"],"cited_turns":n} for i,n in sorted(counts.items(),key=lambda pair:(-pair[1],pair[0]))[:20] if i in items]
            domain_rows=[]
            for domain in db.execute("SELECT id,name FROM domains ORDER BY name"):
                ident=domain["id"]
                queried=sum(ident in json.loads(r["scope"])["domains"] for r in searches)
                retrieved=sum(any(items.get(i,{}).get("domain_id")==ident for i in json.loads(r["returned_ids"])) for r in searches)
                cited=sum(any(items.get(i,{}).get("domain_id")==ident for i in json.loads(r["used_ids"])) for r in turns)
                domain_rows.append({"id":ident,"name":domain["name"],"searches":queried,"retrieved_searches":retrieved,"cited_turns":cited})
            return {"searches":len(searches),"empty_searches":sum(not json.loads(r["returned_ids"]) for r in searches),
                "reported_turns":len(turns),"cited_turns":sum(bool(json.loads(r["used_ids"])) for r in turns),
                "top_knowledge":top,"domains":domain_rows,"window_limit":10000,"conflicts":conflicts}

    def embedding_texts(self, variant, model, limit=100):
        if variant not in {"text","media"}: raise ValueError("Invalid embedding variant")
        with self.connect() as db:
            pending=[]
            for row in db.execute("SELECT * FROM knowledge_items WHERE effective_status IN ('certified','draft','learned') AND id NOT IN (SELECT item_id FROM visual_pages) ORDER BY created_at"):
                text=self._document_text(db,row)[variant]
                digest=hashlib.sha256(text.encode()).hexdigest()
                entry=db.execute("SELECT text_hash FROM embeddings WHERE item_id=? AND variant=? AND model=?",(row["id"],variant,model)).fetchone()
                if not entry or entry["text_hash"]!=digest:
                    pending.append((row["id"],text,digest))
                if len(pending)>=limit: break
            return pending

    def save_embedding(self, ident, variant, model, text_hash, vector):
        arr=np.asarray(vector,dtype=np.float32)
        if variant not in {"text","media"} or arr.ndim!=1 or not 1<=len(arr)<=8192 or not np.isfinite(arr).all() or not np.linalg.norm(arr):
            raise ValueError("Invalid embedding")
        with self.connect(True) as db:
            row=db.execute("SELECT * FROM items WHERE id=?",(ident,)).fetchone()
            if not row or hashlib.sha256(self._document_text(db,row)[variant].encode()).hexdigest()!=text_hash:
                return False
            db.execute("INSERT OR REPLACE INTO embeddings VALUES(?,?,?,?,?,?)",(ident,variant,model,len(arr),text_hash,arr.tobytes()))
        return True

    def search(self, query: str, scope: Scope|None=None, mode: Mode="multimodal_ontorank", top_k=8,
               query_vector=None, model=None, include_drafts=False, include_deprecated=False, as_of=None, *, page_aware=True, visual_query=None, visual_model=None, visual_only=False):
        if mode not in MODES or not 1<=top_k<=20 or not query.strip() or len(query)>2000:
            raise ValueError("Invalid search request")
        if as_of: datetime.strptime(as_of,"%Y-%m-%d")
        terms=tokens(query)
        if not terms: return {"results":[],"mode":mode,"effective_mode":mode,"vector_unavailable":False,"conflicts":[]}
        variant="raw" if mode=="keyword_strict" else "media" if mode in MODAL else "text"
        fts="fts_"+variant
        match=(" AND " if variant=="raw" else " OR ").join('"'+t.replace('"','""')+'"' for t in terms)
        if visual_only and (mode not in MODAL or visual_query is None or not visual_model):
            raise ValueError("Native visual search requires query vectors and a visual model")
        with self.connect() as db:
            use_visual=mode in MODAL and visual_query is not None and bool(visual_model)
            anchors={r[0] for r in db.execute("SELECT item_id FROM visual_pages")}
            eligible={}
            for row in db.execute("SELECT * FROM knowledge_items WHERE effective_status<>'rejected'"):
                item=self._item(row)
                if item["id"] in anchors and not use_visual:
                    continue
                if self.visible(item,scope,include_drafts,include_deprecated,as_of):
                    if as_of and item["status"]=="deprecated" and item["valid_to"]:
                        item["current_status"]="deprecated";item["status"]="certified"
                    elif not as_of and item["status"]=="certified" and item["valid_to"] and item["valid_to"]<=datetime.now(timezone.utc).date().isoformat():
                        item["current_status"]="certified";item["status"]="deprecated"
                    eligible[item["id"]]=item
            # FTS5 BM25 depends on corpus-wide document lengths and term
            # frequency. Filtering results after BM25 lets hidden domains
            # influence even visible ranks. Use a connection-local scoped FTS
            # for scoring, with no persistent duplicate index.
            db.execute("CREATE VIRTUAL TABLE temp.scoped_fts USING fts5(item_id UNINDEXED, content, tokenize='unicode61 remove_diacritics 2')")
            db.execute(f"INSERT INTO temp.scoped_fts SELECT item_id,content FROM {fts} WHERE item_id IN (SELECT value FROM json_each(?))",(dump(list(eligible)),))
            use_pages=bool(page_aware and mode in MODAL and not visual_only)
            pool=max(40,top_k*5)
            lexical_all=[(r["item_id"],float(r["score"])) for r in db.execute("SELECT item_id,bm25(scoped_fts) AS score FROM scoped_fts WHERE scoped_fts MATCH ? ORDER BY score,item_id LIMIT ?",(match,-1 if use_pages else pool))]
            if visual_only: lexical_all=[]
            lexical=lexical_all[:pool]
            dense=[]
            q=np.asarray(query_vector,dtype=np.float32) if query_vector is not None else None
            if not visual_only and variant!="raw" and model and q is not None and q.ndim==1 and np.isfinite(q).all() and np.linalg.norm(q)>0:
                for row in db.execute("SELECT * FROM embeddings WHERE variant=? AND model=? AND dim=?",(variant,model,len(q))):
                    if row["item_id"] not in eligible: continue
                    vec=np.frombuffer(row["vector"],dtype=np.float32)
                    if len(vec)==len(q) and np.isfinite(vec).all() and np.linalg.norm(vec)>0:
                        dense.append((row["item_id"],float(np.dot(q,vec)/(np.linalg.norm(q)*np.linalg.norm(vec)))))
                dense.sort(key=lambda x:(-x[1],x[0]))
            coverage=len(dense)
            # Avoid surfacing irrelevant vectors by themselves: calibrated minimum,
            # rather than filling the result set with arbitrarily weak neighbors.
            dense_all=[x for x in dense if x[1]>=0.30]
            dense=dense_all[:pool]
            page_leaders=[];item_pages={};page_details={}
            if use_pages:
                from .media_retrieval import page_evidence
                page_leaders,item_pages,page_details=page_evidence(db,eligible,match,lexical_all,dense_all,normalize,pool)
            visual_hits=[]; visual_details={}; visual_coverage=0; fused_pages={}
            if use_visual:
                from .visual_retrieval import rank_pages, fuse_page_streams
                visual_hits,native_pages,visual_coverage=rank_pages(db,eligible,visual_query,visual_model,pool)
                if visual_hits:
                    fused_pages,visual_details=fuse_page_streams(page_leaders,item_pages,visual_hits,native_pages)
            ranks={}; details={}
            for label,values in (("bm25",lexical),("vector",dense),("page_context",page_leaders)):
                for i,(ident,score) in enumerate(values,1):
                    ranks[ident]=ranks.get(ident,0)+1/(60+i)
                    details.setdefault(ident,{})[label+"_score"]=score
            for ident,detail in page_details.items():
                details[ident].update(detail)
            if visual_hits:
                # One textual and one visual vote per page. Retain secondary
                # snippets for OntoRank, but prefer distinct source pages first.
                for ident in ranks.keys() & item_pages.keys():
                    ranks[ident]*=.5
                ranks.update(fused_pages)
                for ident,detail in visual_details.items():
                    details.setdefault(ident,{}).update(detail)
            ranked=sorted(ranks,key=lambda x:(-ranks[x],x))
            if variant=="raw":
                ranked=[x[0] for x in lexical]
            direct=set(ranked)
            direct_position={ident:i for i,ident in enumerate(ranked,1)}
            graph_rank={};adjacency={}
            if mode in AUTHORITY and ranks:
                graph_rank,adjacency=personalized_rank(eligible,
                    db.execute("SELECT source_id,target_id,kind FROM edges WHERE status='certified'"),ranks)
                # Add a bounded number of directly linked, scoped candidates.
                # Propagated nodes cannot outrank direct evidence from authority alone.
                neighbors={j for i in direct for j,_ in adjacency.get(i,[])}-direct
                gpeak=max(graph_rank.values(),default=1)
                expansion=sorted((i for i in neighbors if graph_rank.get(i,0)>=0.015 and graph_rank[i]/gpeak>=0.10),key=lambda i:(-graph_rank[i],i))[:min(top_k,12)]
                for ident in expansion:
                    ranked.append(ident);details[ident]={};ranks[ident]=0.0
            # Authorship and usage are only reranking signals; no unrelated node
            # is introduced by authority alone. Positive feedback is de-duplicated.
            used={};negative={};citers={}
            for row in db.execute("SELECT verdict,used_ids FROM feedback WHERE created_at>=date('now','-30 days')"):
                target=used if row["verdict"]=="up" else negative
                for ident in set(json.loads(row["used_ids"])):
                    target[ident]=target.get(ident,0)+1
            for row in db.execute("SELECT session_id,used_ids FROM turn_usage WHERE created_at>=date('now','-30 days') ORDER BY created_at DESC LIMIT 10000"):
                for ident in set(json.loads(row["used_ids"])):
                    if ident in eligible:citers.setdefault(ident,set()).add(row["session_id"])
            peak=max(ranks.values(),default=1)
            gpeak=max(graph_rank.values(),default=1)
            scores={}
            for ident in ranked:
                item=eligible[ident]
                # RRF with k=60 compresses nearby ranks; normalizing by the peak alone
                # lets small authority bonuses overturn even strong lexical ordering.
                # Blend rank discount with RRF strength before bounded reranking.
                relevance=(0.4*ranks[ident]/peak+0.6/math.sqrt(direct_position[ident])) if ident in direct else 0.32*graph_rank.get(ident,0)/gpeak
                # Bounded, inspectable boosts; certification never makes an
                # unrelated document a candidate. Use provenance date, not last edit.
                status={"certified":0.18,"learned":0.0,"draft":-0.12,"deprecated":-0.25,"stale":-0.35}[item["status"]]
                source={"modeled":0.07,"extracted":0.025,"feedback":0.0}[item["source_kind"]]
                usage=max(-0.04,min(0.05,0.012*math.log1p(used.get(ident,0))+0.008*math.log1p(len(citers.get(ident,())))-0.018*math.log1p(negative.get(ident,0))))
                assets=0.025 if item["assets"] else 0.0
                graph=0.08*graph_rank.get(ident,0)/gpeak
                recency=0.0
                date=item["valid_from"] or (item["source_version"][:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}",item["source_version"][:10]) else None)
                if date:
                    try: recency=0.02*math.exp(-max(0,(datetime.now(timezone.utc).date()-datetime.strptime(date,"%Y-%m-%d").date()).days)/365)
                    except ValueError: pass
                score=relevance+(status+source+usage+assets+graph+recency if mode in AUTHORITY else 0)
                scores[ident]=score
                details[ident]={**{k:v for k,v in details[ident].items() if k.startswith(("page_","document_","visual_"))},"bm25_score":details[ident].get("bm25_score"),"vector_score":details[ident].get("vector_score"),
                    "rrf_score":ranks[ident],"normalized_relevance":relevance,"personalized_graph_score":graph_rank.get(ident,0),"graph_expansion":int(ident not in direct),"status_boost":status if mode in AUTHORITY else 0,
                    "source_kind_boost":source if mode in AUTHORITY else 0,"asset_link_boost":assets if mode in AUTHORITY else 0,
                    "citation_sessions":len(citers.get(ident,())),"positive_feedback":used.get(ident,0),"negative_feedback":negative.get(ident,0),
                    "usage_boost":usage if mode in AUTHORITY else 0,"graph_boost":graph if mode in AUTHORITY else 0,
                    "recency_score":recency if mode in AUTHORITY else 0,"final_ontorank_score":score}
            resolutions=[]
            if mode in AUTHORITY:
                # A directly retrieved observation is evidence that its concept
                # is relevant. Transfer that relevance to the governed Page,
                # rather than making the Page wait behind unrelated certified
                # hits. Keep the observed snippet as provenance, not authority.
                inherited=set()
                # A steward's explicit certified supported_by mapping carries
                # canonical concept identity without mutating the source snippet.
                mapped={}
                for e in db.execute("SELECT source_id,target_id FROM edges WHERE status='certified' AND kind='supported_by'"):
                    page=eligible.get(e["source_id"]);snippet=eligible.get(e["target_id"])
                    if page and snippet and page["kind"]=="page" and page["status"]=="certified" and page["domain_id"]==snippet["domain_id"]:
                        mapped.setdefault(snippet["id"],set()).add(page["concept_key"])
                for ident in list(ranked):
                    item=eligible[ident]
                    if item["status"]!="learned" or ident not in direct:continue
                    concepts={item["concept_key"]}|mapped.get(ident,set())
                    governed=[i for i,v in eligible.items() if v["domain_id"]==item["domain_id"] and v["concept_key"] in concepts and v["kind"]=="page" and v["status"]=="certified"]
                    if not governed:continue
                    inherited_relevance=details[ident]["normalized_relevance"]
                    for approved in sorted(governed):
                        target=eligible[approved]
                        # The transferred match uses the Page's own authority
                        # bonuses, not the observation's votes or freshness.
                        source_bonus={"modeled":0.07,"extracted":0.025,"feedback":0.0}[target["source_kind"]]
                        inherited_score=inherited_relevance+0.18+source_bonus+(0.025 if target["assets"] else 0)
                        if approved not in ranked:
                            ranked.append(approved)
                            details[approved]={"bm25_score":None,"vector_score":None,"rrf_score":0.0,"normalized_relevance":0.0,"graph_expansion":0}
                        inherited.add(approved)
                        detail=details[approved]
                        detail["authority_resolution"]=1
                        detail["authority_inherited_relevance"]=max(detail.get("authority_inherited_relevance",0),inherited_relevance)
                        detail["authority_inherited_score"]=max(detail.get("authority_inherited_score",0),inherited_score)
                        scores[approved]=max(scores.get(approved,0),inherited_score,scores[ident]+1e-6)
                        detail["final_ontorank_score"]=scores[approved]
                    resolutions.append({"concept_key":item["concept_key"],"domain_id":item["domain_id"],"learned_id":ident,"governed_ids":sorted(governed)})
                ranked.sort(key=lambda ident:(ident not in direct and ident not in inherited,-scores[ident],ident))
            selection={}
            if item_pages:
                from .media_retrieval import diversify_physical_pages
                ranked,selection=diversify_physical_pages(ranked,scores,item_pages,direct,top_k,unique_first=bool(visual_hits))
                for ident,detail in selection.items():
                    details[ident].update(detail)
            # Preserve conflict visibility for certified definitions of one
            # concept within one domain; never silently choose by popularity.
            concepts={(eligible[i]["domain_id"],eligible[i]["concept_key"]) for i in ranked[:top_k]}
            conflicts=[]
            for domain,concept in sorted(concepts):
                versions=[i["id"] for i in eligible.values() if i["domain_id"]==domain and i["concept_key"]==concept and i["kind"]=="page" and i["status"]=="certified"]
                if len(versions)>1: conflicts.append({"domain_id":domain,"concept_key":concept,"item_ids":versions})
            results=[]
            for ident in ranked[:top_k]:
                item=dict(eligible[ident])
                item["evidence"]=self._evidence(db,ident)
                item["source_stale"]=self.source_stale(db,ident)
                item["score_breakdown"]=details[ident]
                results.append(item)
            unavailable=not visual_only and variant!="raw" and coverage==0
            return {"results":results,"mode":mode,"effective_mode":("native_visual" if visual_only else "lexical_"+variant+("_authority" if mode in AUTHORITY else "") if unavailable else mode),
                    "vector_unavailable":unavailable,"vector_coverage":coverage,"vector_coverage_ratio":round(coverage/max(1,len(eligible)),4) if variant!="raw" else None,"eligible_items":len(eligible),"conflicts":conflicts,"resolutions":resolutions,
                    "visual_applied":bool(visual_hits),"visual_model":visual_model if use_visual else None,"visual_coverage":visual_coverage,
                    "page_context_applied":bool(page_leaders),"page_candidates":len(page_leaders),"page_diversity_applied":bool(selection)}
