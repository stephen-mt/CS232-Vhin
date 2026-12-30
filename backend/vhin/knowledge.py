"""Versioned local modeled knowledge. Drafts never replace a published revision."""
from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .documents import dump, now, uid
from .ontology import KnowledgeInput, knowledge_record, same_evidence

PAGE_STATES = ("draft", "published", "certified", "archived")


class PageInput(KnowledgeInput):
    domain_id: str = Field(pattern=r"^domain:[a-zA-Z0-9_-]{1,80}$")
    concept_key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,119}$")


def page_record(request, catalog, evidence_lookup):
    if request.domain_id not in catalog.nodes or catalog.nodes[request.domain_id]["kind"]!="domain":
        raise ValueError("Choose an existing domain")
    if any(catalog.nodes.get(ref,{}).get("kind") in ("page","snippet","knowledge") for ref in request.asset_ids):
        raise ValueError("Link underlying assets rather than other knowledge records")
    return knowledge_record(request, catalog, evidence_lookup)


def available(record, catalog, evidence_lookup, active_ids=None):
    """Scope and exact source binding are gates, not ranking signals."""
    bound = record.get("bound_snapshot")
    if bound and bound not in (catalog.snapshot_id, catalog.base_snapshot_id):
        return False
    if record.get("domain_id") and record["domain_id"] not in catalog.nodes:
        return False
    if not set(record.get("asset_ids", [])).issubset(catalog.nodes):
        return False
    if active_ids is not None and any(ref.startswith("document:") and ref[9:] not in active_ids for ref in record.get("asset_ids", [])):
        return False
    try:
        return all("document:"+e["document_id"] in catalog.nodes
                   and (active_ids is None or e["document_id"] in active_ids)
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

            db.execute("""CREATE TABLE IF NOT EXISTS ontology_snippets(
                id TEXT PRIMARY KEY, source_key TEXT NOT NULL, data TEXT NOT NULL,
                state TEXT NOT NULL, created_at TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS ontology_snippet_sources ON ontology_snippets(source_key)")
            db.execute("CREATE TABLE IF NOT EXISTS ontology_schema(key TEXT PRIMARY KEY)")
            # Older active rows were activated without review. Preserve them,
            # but quarantine them once; explicit approvals survive restarts.
            if db.execute("INSERT OR IGNORE INTO ontology_schema VALUES('review-required-v2')").rowcount:
                db.execute("UPDATE ontology_snippets SET state='pending' WHERE state='active'")
            db.execute("CREATE TABLE IF NOT EXISTS ontology_ranking(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ontology_vectors(model TEXT,key TEXT,data TEXT,PRIMARY KEY(model,key))")
            db.execute("CREATE TABLE IF NOT EXISTS ontology_sql_origins(source_digest TEXT NOT NULL, session_id TEXT NOT NULL, receipt_id TEXT NOT NULL, PRIMARY KEY(source_digest,session_id,receipt_id))")
            # Keep IDs for earlier citations; duplicate legacy SQL rows are
            # quarantined and collapsed on listing/attachment via migration.
            if db.execute("INSERT OR IGNORE INTO ontology_schema VALUES('canonical-snippets-v2')").rowcount:
                rows=list(db.execute("SELECT * FROM ontology_snippets ORDER BY created_at,id"))
                seen={}
                for row in rows:
                    data=json.loads(row["data"])
                    key=snippet_identity(data)
                    if data["source_kind"]=="sql":
                        db.execute("INSERT OR IGNORE INTO ontology_sql_origins VALUES(?,?,?)",(data["source_digest"],data["session_id"],data["source_id"]))
                    if key in seen:
                        # A rejection in any old duplicate remains a rejection.
                        if row["state"]=="rejected":
                            db.execute("UPDATE ontology_snippets SET state='rejected' WHERE id=?",(seen[key],))
                        db.execute("UPDATE ontology_snippets SET state='superseded',source_key=? WHERE id=?",("legacy:"+row["id"],row["id"]))
                    else:
                        seen[key]=row["id"]
                        db.execute("UPDATE ontology_snippets SET source_key=? WHERE id=?",(key,row["id"]))
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ontology_snippet_identity ON ontology_snippets(source_key)")
            db.execute("CREATE INDEX IF NOT EXISTS ontology_snippet_state ON ontology_snippets(state)")

    def create_domain(self, title, description, parent_id, asset_ids, catalog):
        if parent_id and catalog.nodes.get(parent_id,{}).get("kind")!="domain":
            raise ValueError("Unknown parent domain")
        if any(catalog.nodes.get(a,{}).get("kind") not in ("dataset","metric","concept","document") for a in asset_ids):
            raise ValueError("Link existing datasets, metrics, concepts or documents")
        ident="domain:"+uid()
        data={"id":ident,"title":title,"description":description,"parent_id":parent_id,
              "asset_ids":list(dict.fromkeys(asset_ids))}
        with self.workspace.db(True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS ontology_domains(id TEXT PRIMARY KEY,data TEXT NOT NULL)")
            db.execute("INSERT INTO ontology_domains VALUES(?,?)",(ident,dump(data)))
        return data

    def domains(self):
        with self.workspace.db() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ontology_domains'").fetchone():return []
            return [json.loads(r[0]) for r in db.execute("SELECT data FROM ontology_domains ORDER BY rowid")]

    def _usage_schema(self,db):
        db.execute("""CREATE TABLE IF NOT EXISTS ontology_searches(
            id TEXT PRIMARY KEY, actor TEXT NOT NULL, query TEXT NOT NULL,
            data TEXT NOT NULL, created_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS ontology_feedback(
            search_id TEXT, asset_id TEXT, version TEXT, actor TEXT,
            rating TEXT NOT NULL, cited INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(search_id,asset_id))""")
        if "updated_at" not in {r[1] for r in db.execute("PRAGMA table_info(ontology_feedback)")}:
            db.execute("ALTER TABLE ontology_feedback ADD COLUMN updated_at TEXT")

    @staticmethod
    def version(node):
        return str(node.get("revision") or node.get("source_digest") or
                   digest([node["title"],node["description"]]))

    def record_search(self, actor,query,result,catalog):
        ident=uid()
        rows=[{"id":r["id"],"version":self.version(catalog.nodes[r["id"]]),
               "kind":r["kind"],"domain_id":catalog.nodes[r["id"]].get("domain_id")} for r in result["results"]]
        with self.workspace.db(True) as db:
            self._usage_schema(db)
            db.execute("INSERT INTO ontology_searches VALUES(?,?,?,?,?)",(ident,actor,query,dump(rows),now()))
        return ident

    def submit_feedback(self, search_id, asset_id, rating, *, actor=None):
        if rating not in ("helpful","unhelpful","cited"):
            raise ValueError("Unknown feedback rating")
        with self.workspace.db(True) as db:
            self._usage_schema(db)
            search=db.execute("SELECT * FROM ontology_searches WHERE id=?",(search_id,)).fetchone()
            if not search or (actor is not None and search["actor"]!=actor):
                raise ValueError("Unknown search or incorrect feedback scope")
            match=next((r for r in json.loads(search["data"]) if r["id"]==asset_id),None)
            if not match: raise ValueError("Feedback must reference a returned asset")
            db.execute("""INSERT INTO ontology_feedback(search_id,asset_id,version,actor,rating,cited,updated_at) VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(search_id,asset_id) DO UPDATE SET
                rating=CASE WHEN excluded.rating='cited' THEN rating ELSE excluded.rating END,
                cited=MAX(cited,excluded.cited),
                updated_at=CASE WHEN excluded.rating='cited' THEN updated_at ELSE excluded.updated_at END""",
                (search_id,asset_id,match["version"],search["actor"],rating,int(rating=="cited"),now()))
        return {"search_id":search_id,"asset_id":asset_id,"rating":rating}

    def feedback_counts(self,catalog):
        with self.workspace.db(True) as db:
            self._usage_schema(db)
            rows=list(db.execute("""SELECT asset_id,version,actor,rating,rowid FROM ontology_feedback
                WHERE rating IN ('helpful','unhelpful') AND actor='local' ORDER BY updated_at,rowid"""))
        # One vote per actor and version, not per retrieval/retry.
        votes={}
        for row in rows:
            node=catalog.nodes.get(row["asset_id"])
            if node and self.version(node)==row["version"]:
                votes[(row["asset_id"],row["actor"])]=row["rating"]
        counts={}
        for (asset,_),rating in votes.items():
            count=counts.setdefault(asset,{"helpful":0,"unhelpful":0})
            count[rating]+=1
        return counts

    def usage(self):
        with self.workspace.db(True) as db:
            self._usage_schema(db)
            rows=list(db.execute("SELECT * FROM ontology_searches ORDER BY created_at DESC LIMIT 1000"))
            feedback=list(db.execute("SELECT * FROM ontology_feedback"))
        by_id={}
        misses=[]
        for row in rows:
            assets=json.loads(row["data"])
            if not assets and row["query"]: misses.append(row["query"])
            for a in assets:
                d=by_id.setdefault(a["id"],{"retrieved":0,"cited":0,"helpful":0,"unhelpful":0})
                d["retrieved"]+=1
        active_searches={r["id"] for r in rows}
        for f in feedback:
            if f["search_id"] not in active_searches or f["asset_id"] not in by_id: continue
            d=by_id[f["asset_id"]]
            d["cited"]+=f["cited"]
            if f["rating"] in ("helpful","unhelpful"):d[f["rating"]]+=1
        return {"searches":len(rows),"empty_searches":len(misses),"recent_misses":misses[:10],
                "assets":by_id,"window":"last 1000 searches"}

    def ranking_profile(self):
        from .context_rank import RankingProfile
        with self.workspace.db() as db:
            row=db.execute("SELECT data FROM ontology_ranking WHERE id=1").fetchone()
        return RankingProfile.model_validate_json(row[0]) if row else RankingProfile()

    def save_ranking_profile(self, profile):
        with self.workspace.db(True) as db:
            db.execute("INSERT INTO ontology_ranking VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                       (profile.model_dump_json(),))
        return profile

    def context_vector(self, model,key):
        with self.workspace.db() as db:
            row=db.execute("SELECT data FROM ontology_vectors WHERE model=? AND key=?",(model,key)).fetchone()
            return json.loads(row[0]) if row else None

    def context_vectors(self, model, keys):
        keys=list(dict.fromkeys(keys))
        vectors={}
        with self.workspace.db() as db:
            for start in range(0,len(keys),500):
                batch=keys[start:start+500]
                placeholders=",".join("?" for _ in batch)
                rows=db.execute(f"SELECT key,data FROM ontology_vectors WHERE model=? AND key IN ({placeholders})",(model,*batch))
                vectors.update((r[0],json.loads(r[1])) for r in rows)
        return vectors

    def save_context_vector(self, model,key,vector):
        with self.workspace.db(True) as db:
            db.execute("INSERT OR IGNORE INTO ontology_vectors VALUES(?,?,?)",(model,key,dump(vector)))

    def register_sql_origin(self, source):
        if source["source_kind"]!="sql": return
        with self.workspace.db(True) as db:
            db.execute("INSERT OR IGNORE INTO ontology_sql_origins VALUES(?,?,?)",
                       (source["source_digest"],source["session_id"],source["source_id"]))

    def sql_origins(self):
        with self.workspace.db() as db:
            out={}
            for row in db.execute("SELECT * FROM ontology_sql_origins"):
                out.setdefault(row["source_digest"],[]).append({"session_id":row["session_id"],"source_id":row["receipt_id"]})
            return out

    def pending_count(self):
        with self.workspace.db() as db:
            return db.execute("SELECT count(*) FROM ontology_snippets WHERE state='pending'").fetchone()[0]

    def claim_learning(self, ident, source, model, *, retry=False):
        cutoff = (datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()
        with self.workspace.db(True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ontology_learning_runs(
                id TEXT PRIMARY KEY, source_kind TEXT NOT NULL, source_id TEXT NOT NULL,
                model TEXT NOT NULL, state TEXT NOT NULL, accepted INTEGER NOT NULL,
                rejected INTEGER NOT NULL, error TEXT, updated_at TEXT NOT NULL)""")
            old = db.execute("SELECT * FROM ontology_learning_runs WHERE id=?",(ident,)).fetchone()
            if old:
                if old["state"]=="done" or (old["state"]=="failed" and not retry):
                    return False
                if old["state"]=="running" and old["updated_at"]>cutoff:
                    return False
                db.execute("UPDATE ontology_learning_runs SET state='running',error=NULL,updated_at=? WHERE id=?",(now(),ident))
            else:
                db.execute("INSERT INTO ontology_learning_runs VALUES(?,?,?,?,'running',0,0,NULL,?)",
                           (ident,source["source_kind"],source["source_id"],model,now()))
            return True

    def finish_learning(self, ident,status,accepted,rejected,error=None):
        with self.workspace.db(True) as db:
            db.execute("UPDATE ontology_learning_runs SET state=?,accepted=?,rejected=?,error=?,updated_at=? WHERE id=?",
                       (status,accepted,rejected,error,now(),ident))

    def learning_runs(self):
        with self.workspace.db() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ontology_learning_runs'").fetchone():
                return []
            return [dict(r) for r in db.execute("SELECT * FROM ontology_learning_runs ORDER BY updated_at DESC")]

    def put_snippet(self, data):
        identity = snippet_identity(data)
        self.register_sql_origin(data)
        with self.workspace.db(True) as db:
            db.execute("INSERT OR IGNORE INTO ontology_snippets VALUES(?,?,?,'pending',?)",
                       (identity,identity,dump(data),now()))
            row=db.execute("SELECT * FROM ontology_snippets WHERE source_key=?",(identity,)).fetchone()
            return self.snippet_row(row)

    @staticmethod
    def snippet_row(row):
        return json.loads(row["data"]) | {k:row[k] for k in ("id","state","created_at")}

    def snippets(self, *, active_only=False):
        with self.workspace.db() as db:
            where=" WHERE state='active'" if active_only else ""
            return [self.snippet_row(r) for r in db.execute(
                "SELECT * FROM ontology_snippets"+where+" ORDER BY created_at DESC,id")]

    def review_snippet(self, ident, status):
        if status not in ("active","rejected","pending"):
            raise ValueError("Invalid snippet state")
        with self.workspace.db(True) as db:
            if not db.execute("UPDATE ontology_snippets SET state=? WHERE id=? AND state!='superseded'",(status,ident)).rowcount:
                raise KeyError(ident)
            return self.snippet_row(db.execute("SELECT * FROM ontology_snippets WHERE id=?",(ident,)).fetchone())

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


def attach_pages(catalog, records, evidence_lookup, active_ids=None):
    for page in records:
        if not available(page, catalog, evidence_lookup, active_ids):
            continue
        ident = "page:"+page["id"]
        catalog._put(ident, "page", page["title"], page["description"], {
            "aliases":page["aliases"], "source":"Modeled Page", "domain_id":page["domain_id"],
            "concept_key":page["concept_key"], "state":page["state"], "revision":page["revision"], "created_at":page["created_at"],
            "evidence_links":page["evidence_links"], "bound_snapshot":page["bound_snapshot"],
        })
        catalog._link(page["domain_id"], ident, "contains")
        refs = set(page["asset_ids"]) | {"document:"+e["document_id"] for e in page["evidence_links"]}
        for ref in sorted(refs):
            catalog._link(ident, ref, "context_for")


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def normalize_claim(value):
    return " ".join(value.casefold().split())


def snippet_identity(data):
    # SQL identity uses statement + params + snapshot digest, not transient
    # receipt IDs. Document observations remain bound to exact evidence units.
    source=data["source_digest"] if data["source_kind"]=="sql" else [data["source_id"],data["source_digest"]]
    return digest([data["source_kind"],source,data.get("domain_id"),data["concept_key"],
                   normalize_claim(data["description"]),data["quote"],sorted(data.get("asset_ids",[]))])


class SnippetClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1,max_length=200)
    description: str = Field(min_length=1,max_length=1500)
    concept_key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,119}$")
    quote: str = Field(min_length=1,max_length=2000)
    domain_id: str | None = None
    asset_ids: list[str] = Field(default_factory=list,max_length=10)


def document_source(ev):
    from .ontology import evidence_reference
    # Only literal extracted text/table, not model-generated visual summaries.
    text = "\n".join(v for v in (ev.get("raw_text"),ev.get("table_markdown")) if v)
    return {"source_kind":"document","source_id":ev["id"],"source_digest":digest(text),
            "text":text,"evidence_links":[evidence_reference(ev)],"bound_snapshot":None}


def sql_source(session_id, receipt):
    if not receipt.get("snapshot_id") or not receipt.get("sql"):
        raise ValueError("A saved executed SQL result is required")
    return {"source_kind":"sql","source_id":receipt["id"],"session_id":session_id,
            "source_digest":digest([receipt["sql"],receipt.get("sql_params",[]),receipt["snapshot_id"]]),
            "text":receipt["sql"],"evidence_links":[],"bound_snapshot":receipt["snapshot_id"],
            "source_assets":["dataset:"+name for name in receipt.get("tables",[])]}


def snippet_record(claim, source, catalog):
    if not claim.quote.strip() or claim.quote not in source["text"]:
        raise ValueError("Snippet requires an exact source quote")
    if any(x not in catalog.nodes or catalog.nodes[x]["kind"] in ("knowledge","page","snippet") for x in claim.asset_ids):
        raise ValueError("Snippet contains an unknown or unsupported asset")
    if claim.domain_id and (claim.domain_id not in catalog.nodes or catalog.nodes[claim.domain_id]["kind"] != "domain"):
        raise ValueError("Unknown snippet domain")
    assets = sorted(set(claim.asset_ids+source.get("source_assets",[])))
    bound=source["bound_snapshot"]
    if not bound and any(catalog.nodes.get(a,{}).get("kind") in ("dataset","metric","concept") for a in assets):
        bound=catalog.snapshot_id
    return claim.model_dump() | {k:v for k,v in source.items() if k not in ("text","source_assets")} | {"asset_ids":assets,"bound_snapshot":bound}


def snippet_source(record, catalog, evidence_lookup, result_lookup, active_ids, origins=None):
    """Return a live, scoped source; exact quote is rechecked at read time."""
    if not available(record,catalog,evidence_lookup,active_ids): return None
    try:
        if record["source_kind"]=="document":
            ev=evidence_lookup(record["source_id"])
            source=document_source(ev)
            if ev["document_id"] in active_ids and source["source_digest"]==record["source_digest"] and record["quote"] in source["text"]:
                return source
        elif record["source_kind"]=="sql":
            refs=(origins or {}).get(record["source_digest"],[]) or [record]
            for ref in refs:
                try:
                    receipt=result_lookup(ref["session_id"],ref["source_id"])
                    source=sql_source(ref["session_id"],receipt)
                    if source["source_digest"]==record["source_digest"] and record["quote"] in source["text"]:
                        return source
                except (KeyError,ValueError): continue
    except (KeyError,ValueError): pass
    return None


def snippet_available(record,catalog,evidence_lookup,result_lookup,active_ids,origins=None):
    return record["state"]=="active" and snippet_source(record,catalog,evidence_lookup,result_lookup,active_ids,origins) is not None


def attach_snippets(catalog, records, evidence_lookup, result_lookup, active_ids, origins=None):
    for record in records:
        if record["state"]!="active": continue
        source=snippet_source(record,catalog,evidence_lookup,result_lookup,active_ids,origins)
        if source is None: continue
        ident="snippet:"+record["id"]
        catalog._put(ident,"snippet",record["title"],record["description"],{
            "source":"Human-reviewed observation (not certified)", "source_kind":record["source_kind"],
            "source_id":source["source_id"], "source_digest":record["source_digest"],
            "quote":record["quote"], "concept_key":record["concept_key"], "domain_id":record.get("domain_id"),
            "state":record["state"], "created_at":record["created_at"], "evidence_links":record["evidence_links"],
            "bound_snapshot":record["bound_snapshot"],
            **({"session_id":source["session_id"]} if source["source_kind"]=="sql" else {}),
        })
        refs=set(record["asset_ids"])|{"document:"+e["document_id"] for e in record["evidence_links"]}
        for ref in sorted(refs): catalog._link(ident,ref,"derived_from")
        if record.get("domain_id"): catalog._link(record["domain_id"],ident,"contains")


def attach_domains(catalog, records):
    # Persisted domains created only under already existing domains; insertion
    # order preserves hierarchy. Out-of-scope links are omitted.
    for r in records:
        if r["parent_id"] and r["parent_id"] not in catalog.nodes: continue
        catalog._put(r["id"],"domain",r["title"],r["description"],{
            "source":"Workspace domain","parent_id":r["parent_id"]})
        if r["parent_id"]:catalog._link(r["parent_id"],r["id"],"contains")
        for ref in r["asset_ids"]:
            if ref in catalog.nodes:catalog._link(r["id"],ref,"contains")
