"""Document catalog and immutable source evidence. No knowledge lifecycle.

The API and the single ingestion worker share SQLite in WAL mode. An upload is
published atomically only after extraction, geometry validation and lexical indexing.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time
import unicodedata
import uuid

import numpy as np

PROCESSING = ('layout', 'vision', 'raster', 'pdf_text', 'ocr')
STRATEGIES = ('text', 'structure', 'vision', 'native')
TEXT_STRATEGIES = STRATEGIES[:3]
ID = re.compile(r'^[a-zA-Z0-9_-]{1,100}$')


def uid():
    return uuid.uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def normalize(text):
    return unicodedata.normalize('NFKC', text).casefold()


def representation(ev, strategy):
    """Nested representations; identifiers, labels and gold answers are excluded."""
    text = ev['raw_text'] or ''
    if strategy in ('structure', 'vision'):
        text += '\n' + (ev.get('table_markdown') or '')
    if strategy == 'vision':
        text += '\n' + (ev.get('summary') or '')
    return text.strip()


DOCUMENT_SCHEMA = """CREATE TABLE IF NOT EXISTS documents(
 id TEXT PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT NOT NULL,
 mime TEXT NOT NULL, strategy TEXT NOT NULL, status TEXT NOT NULL,
 pages INTEGER NOT NULL DEFAULT 0, error TEXT, processing TEXT,
 stage TEXT NOT NULL DEFAULT 'queued', progress INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 generation INTEGER NOT NULL DEFAULT 1,
 UNIQUE(sha256,strategy,generation)
);"""
SCHEMA = DOCUMENT_SCHEMA + """
CREATE TABLE IF NOT EXISTS source_active(
 sha256 TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id)
);
CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
 page_num INTEGER, element_type TEXT NOT NULL, bbox TEXT,
 page_width INTEGER, page_height INTEGER, page_image_path TEXT, crop_image_path TEXT,
 raw_text TEXT NOT NULL, table_markdown TEXT, table_html TEXT, summary TEXT,
 vision_enriched INTEGER NOT NULL DEFAULT 0, chart_data TEXT
);
CREATE INDEX IF NOT EXISTS evidence_document ON evidence(document_id,page_num);
CREATE TABLE IF NOT EXISTS embeddings(
 evidence_id TEXT NOT NULL REFERENCES evidence(id), strategy TEXT NOT NULL,
 model TEXT NOT NULL, dim INTEGER NOT NULL, vector BLOB NOT NULL,
 PRIMARY KEY(evidence_id,strategy,model)
);
CREATE TABLE IF NOT EXISTS visual_embeddings(
 evidence_id TEXT NOT NULL REFERENCES evidence(id), model TEXT NOT NULL,
 asset_sha TEXT NOT NULL, tokens INTEGER NOT NULL, dim INTEGER NOT NULL,
 vectors BLOB NOT NULL, PRIMARY KEY(evidence_id,model)
);
CREATE TABLE IF NOT EXISTS extraction_runs(
 id TEXT PRIMARY KEY, request TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL,
 rows TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS classification_runs(
 id TEXT PRIMARY KEY, request TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL,
 rows TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS classification_annotations(
 document_id TEXT PRIMARY KEY REFERENCES documents(id), taxonomy TEXT NOT NULL, result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingestion_heartbeat(singleton INTEGER PRIMARY KEY CHECK(singleton=1), seen_at REAL NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS lexical USING fts5(
 evidence_id UNINDEXED,strategy UNINDEXED,content,tokenize='unicode61 remove_diacritics 2'
);
"""


class DocumentStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            # Never silently run against the v2 ontology database.
            cols = {r[1] for r in db.execute('PRAGMA table_info(documents)')}
            if cols and 'strategy' not in cols:
                raise ValueError('Use a new Vhin document database; legacy ontology data is unchanged.')
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)
        self._migrate_versions()
        with self.connect(True) as db:
            if "chart_data" not in {r[1] for r in db.execute("PRAGMA table_info(evidence)")}:
                db.execute("ALTER TABLE evidence ADD COLUMN chart_data TEXT")

    def _migrate_versions(self):
        # The old UNIQUE(sha256,strategy) constraint prevents actual reprocessing.
        # Preserve IDs and dependants; a transactional table rebuild is required.
        db=sqlite3.connect(self.path,timeout=30)
        try:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("BEGIN IMMEDIATE")
            columns=[r[1] for r in db.execute("PRAGMA table_info(documents)")]
            if "generation" not in columns:
                db.execute(DOCUMENT_SCHEMA.replace("IF NOT EXISTS documents","documents_new"))
                names=",".join(columns)
                db.execute(f"INSERT INTO documents_new({names}) SELECT {names} FROM documents")
                db.execute("DROP TABLE documents")
                db.execute("ALTER TABLE documents_new RENAME TO documents")
            # Existing workspaces initially prefer the most recent complete
            # ready version. Explicit active choices survive every restart.
            db.execute("""INSERT OR IGNORE INTO source_active(sha256,document_id)
                SELECT sha256,id FROM documents WHERE status='ready'
                ORDER BY CASE WHEN json_extract(processing,'$.quality')='partial' THEN 1 ELSE 0 END,
                         created_at DESC,id DESC""")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Document version migration found invalid references")
            db.commit()
        except BaseException:
            db.rollback();raise
        finally:db.close()

    def active_ids(self):
        with self.connect() as db:
            return [r[0] for r in db.execute("SELECT a.document_id FROM source_active a JOIN documents d ON d.id=a.document_id WHERE d.status='ready' ORDER BY a.sha256")]

    def activate(self, ident):
        with self.connect(True) as db:
            row=db.execute("SELECT sha256,status FROM documents WHERE id=?",(ident,)).fetchone()
            if not row:raise KeyError(ident)
            if row["status"]!="ready":raise ValueError("Only a ready version can become active")
            db.execute("INSERT INTO source_active VALUES(?,?) ON CONFLICT(sha256) DO UPDATE SET document_id=excluded.document_id",(row["sha256"],ident))

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db
            if write:
                db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def heartbeat(self):
        with self.connect(True) as db:
            db.execute("INSERT INTO ingestion_heartbeat VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET seen_at=excluded.seen_at",(time.time(),))

    def ingestion_health(self, stale_after=20):
        with self.connect() as db:
            row=db.execute("SELECT seen_at FROM ingestion_heartbeat WHERE singleton=1").fetchone()
        age=max(0,time.time()-row[0]) if row else None
        return {"state":"not_seen" if age is None else "online" if age<=stale_after else "stale",
                "last_seen_seconds":round(age,1) if age is not None else None}

    def reset_vectors(self,strategy,model,identifiers):
        """Invalidate only the requested derived index before rebuilding."""
        with self.connect(True) as db:
            if strategy=="native":
                db.execute("DELETE FROM visual_embeddings WHERE model=? AND evidence_id IN (SELECT value FROM json_each(?))",(model,dump(list(identifiers))))
            elif strategy in TEXT_STRATEGIES:
                db.execute("DELETE FROM embeddings WHERE strategy=? AND model=? AND evidence_id IN (SELECT value FROM json_each(?))",(strategy,model,dump(list(identifiers))))
            else:
                raise ValueError("Unknown retrieval strategy")

    def register(self, ident, filename, sha256, mime, strategy, *, reprocess=False):
        if not ID.fullmatch(ident) or strategy not in PROCESSING:
            raise ValueError('Invalid document ID or processing strategy')
        with self.connect(True) as db:
            old = db.execute('SELECT id,generation,status FROM documents WHERE sha256=? AND strategy=? ORDER BY generation DESC LIMIT 1',(sha256,strategy)).fetchone()
            if old and (not reprocess or old['status'] in ('queued','processing')):
                return {'id': old[0], 'duplicate': True}
            db.execute("""INSERT INTO documents(id,filename,sha256,mime,strategy,status,created_at,updated_at,generation)
                VALUES(?,?,?,?,?,'queued',?,?,?)""", (ident,filename,sha256,mime,strategy,now(),now(),old["generation"]+1 if old else 1))
        return {'id': ident, 'duplicate': False}

    def recover(self):
        with self.connect(True) as db:
            db.execute("UPDATE documents SET status='queued',stage='Recovered after restart',progress=0,updated_at=? WHERE status='processing'",(now(),))

    def next_job_kind(self):
        """One worker, oldest queued job across the three processing queues."""
        with self.connect() as db:
            row=db.execute("""SELECT kind FROM (
                SELECT 'document' AS kind, created_at, id FROM documents WHERE status='queued'
                UNION ALL SELECT 'extraction',CASE WHEN json_array_length(rows)=0 THEN created_at ELSE updated_at END,id FROM extraction_runs WHERE status='queued'
                UNION ALL SELECT 'classification',CASE WHEN json_array_length(rows)=0 THEN created_at ELSE updated_at END,id FROM classification_runs WHERE status='queued'
            ) ORDER BY created_at,id LIMIT 1""").fetchone()
            return row["kind"] if row else None

    def claim(self):
        with self.connect(True) as db:
            row = db.execute("SELECT * FROM documents WHERE status='queued' ORDER BY created_at,id LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE documents SET status='processing',stage='Extracting document',progress=10,updated_at=? WHERE id=?",(now(),row['id']))
            return dict(row)

    def progress(self, ident, stage, progress):
        with self.connect(True) as db:
            db.execute("UPDATE documents SET stage=?,progress=?,updated_at=? WHERE id=? AND status='processing'",(stage,progress,now(),ident))

    def fail(self, ident, message):
        with self.connect(True) as db:
            db.execute("UPDATE documents SET status='failed',error=?,stage='Failed',updated_at=? WHERE id=? AND status='processing'",(str(message)[:1000],now(),ident))

    def retry(self, ident):
        with self.connect(True) as db:
            if not db.execute("UPDATE documents SET status='queued',stage='Queued',progress=0,error=NULL,updated_at=? WHERE id=? AND status='failed'",(now(),ident)).rowcount:
                raise ValueError('Only failed documents can be retried')

    @staticmethod
    def _document(row):
        d = dict(row)
        d['processing'] = json.loads(d['processing']) if d['processing'] else None
        if 'active' in d:d['active']=bool(d['active'])
        return d

    @staticmethod
    def _evidence(row):
        e = dict(row)
        e['bbox'] = json.loads(e['bbox']) if e['bbox'] else None
        e['vision_enriched'] = bool(e['vision_enriched'])
        e['chart_data'] = json.loads(e['chart_data']) if e.get('chart_data') else None
        return e

    def list_documents(self):
        with self.connect() as db:
            return [self._document(r) for r in db.execute("SELECT d.*,EXISTS(SELECT 1 FROM source_active a WHERE a.document_id=d.id) AS active,(SELECT count(*) FROM evidence e WHERE e.document_id=d.id) AS evidence_count,(SELECT count(*) FROM evidence e WHERE e.document_id=d.id AND (length(trim(coalesce(e.raw_text,'')))>0 OR length(trim(coalesce(e.table_markdown,'')))>0)) AS text_evidence_count,(SELECT count(*) FROM evidence e WHERE e.document_id=d.id AND (e.vision_enriched=1 AND (length(trim(coalesce(e.summary,'')))>0 OR e.chart_data IS NOT NULL))) AS visual_evidence_count FROM documents d ORDER BY created_at DESC,id")]

    def document(self, ident):
        with self.connect() as db:
            row = db.execute('SELECT d.*,EXISTS(SELECT 1 FROM source_active a WHERE a.document_id=d.id) AS active FROM documents d WHERE id=?',(ident,)).fetchone()
            if row is None:
                raise KeyError(ident)
            return self._document(row)

    def evidence(self, ident):
        with self.connect() as db:
            row = db.execute('SELECT e.*,d.filename,d.sha256 FROM evidence e JOIN documents d ON d.id=e.document_id WHERE e.id=?',(ident,)).fetchone()
            if row is None:
                raise KeyError(ident)
            return self._evidence(row)

    def document_evidence(self, ident, *, reading_order=False):
        self.document(ident)
        with self.connect() as db:
            order='page_num,e.rowid' if reading_order else 'page_num,e.element_type,e.id'
            return [self._evidence(r) for r in db.execute('SELECT e.*,d.filename,d.sha256 FROM evidence e JOIN documents d ON d.id=e.document_id WHERE e.document_id=? ORDER BY '+order,(ident,))]

    def complete(self, ident, result, *, parsed=False):
        """Parsed benchmark data has no physical geometry, never invented pages."""
        entries = result['evidence']
        pages = result.get('pages',0)
        if not entries or len(entries)>1600 or (not parsed and not 1<=pages<=60):
            raise ValueError('No usable extraction or document exceeds limits')
        start = time.perf_counter()
        lexical_cost = {strategy:{"seconds":0.0,"content_bytes":0,"entries":0} for strategy in TEXT_STRATEGIES}
        with self.connect(True) as db:
            d = db.execute('SELECT * FROM documents WHERE id=?',(ident,)).fetchone()
            if not d or d['status'] not in ('processing','queued'):
                raise ValueError('Document is not pending')
            for e in entries:
                eid = e['id']
                if not ID.fullmatch(eid):
                    raise ValueError('Invalid evidence ID')
                bbox = e.get('bbox')
                page = e.get('page_num')
                path = e.get('page_image_path')
                crop = e.get('crop_image_path')
                if not parsed:
                    valid = (bbox and len(bbox)==4 and 0<=bbox[0]<bbox[2]<=1 and 0<=bbox[1]<bbox[3]<=1
                             and isinstance(page,int) and 1<=page<=pages and e['page_width']>0 and e['page_height']>0
                             and path==f'{ident}/pages/page_{page}.png'
                             and (not crop or crop==f'{ident}/crops/{eid}.png'))
                    if not valid:
                        raise ValueError('Invalid evidence provenance')
                    if e['element_type']=='page_image' and (bbox!=[0,0,1,1] or crop or e.get('raw_text')):
                        raise ValueError('Invalid native page anchor')
                elif any(x is not None for x in (bbox,page,path,crop)):
                    raise ValueError('Parsed evidence cannot claim original image coordinates')
                db.execute('INSERT INTO evidence(id,document_id,page_num,element_type,bbox,page_width,page_height,page_image_path,crop_image_path,raw_text,table_markdown,table_html,summary,vision_enriched,chart_data) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (eid,ident,page,e['element_type'],dump(bbox) if bbox is not None else None,e.get('page_width'),e.get('page_height'),
                     path,crop,e.get('raw_text',''),e.get('table_markdown'),e.get('table_html'),e.get('summary'),int(bool(e.get('vision_enriched'))),dump(e['chart_data']) if e.get('chart_data') else None))
                if e['element_type']=='page_image':
                    continue
                for strategy in TEXT_STRATEGIES:
                    started = time.perf_counter()
                    text = normalize(representation(e,strategy))
                    if text:
                        db.execute('INSERT INTO lexical VALUES(?,?,?)',(eid,strategy,text))
                        lexical_cost[strategy]['content_bytes'] += len(text.encode())
                        lexical_cost[strategy]['entries'] += 1
                    lexical_cost[strategy]['seconds'] += time.perf_counter()-started
            report = dict(result.get('processing') or {})
            report['lexical_index_seconds'] = round(time.perf_counter()-start,4)
            report['lexical_by_representation'] = lexical_cost
            db.execute("UPDATE documents SET status='ready',stage='Ready',progress=100,pages=?,processing=?,error=NULL,updated_at=? WHERE id=?",
                       (pages,dump(report),now(),ident))
            db.execute("INSERT OR IGNORE INTO source_active VALUES(?,?)",(d["sha256"],ident))

    def record_export(self,ident,result):
        with self.connect(True) as db:
            row=db.execute("SELECT processing FROM documents WHERE id=? AND status='ready'",(ident,)).fetchone()
            if row is None:raise ValueError("Document must be ready")
            report=json.loads(row[0] or "{}")
            report["markdown_export"]=result
            db.execute("UPDATE documents SET processing=?,updated_at=? WHERE id=?",(dump(report),now(),ident))

    def eligible(self, document_ids=None):
        if document_ids is None:document_ids=self.active_ids()
        if document_ids is not None and len(document_ids)>500:
            raise ValueError('Select at most 500 documents')
        with self.connect() as db:
            if document_ids is not None:
                ready={r[0] for r in db.execute("SELECT id FROM documents WHERE status='ready'")}
                if not set(document_ids).issubset(ready):
                    raise ValueError("Document selection contains an unknown or not-ready document; refresh the library")
            rows = db.execute("""SELECT e.*,d.filename,d.sha256,d.strategy AS processing_strategy
                FROM evidence e JOIN documents d ON d.id=e.document_id
                WHERE d.status='ready' AND (? IS NULL OR d.id IN (SELECT value FROM json_each(?)))
                ORDER BY e.id""",(None if document_ids is None else 1,dump(document_ids or [])))
            return {r['id']:self._evidence(r) for r in rows}

    def save_embedding(self, ident, strategy, model, vector):
        a = np.asarray(vector,dtype=np.float32)
        if strategy not in TEXT_STRATEGIES or a.ndim!=1 or not 1<=len(a)<=8192 or not np.isfinite(a).all() or not np.linalg.norm(a):
            raise ValueError('Invalid text vector')
        with self.connect(True) as db:
            db.execute('INSERT OR REPLACE INTO embeddings VALUES(?,?,?,?,?)',(ident,strategy,model,len(a),a.astype('<f4').tobytes()))

    def existing_vectors(self, strategy, model):
        with self.connect() as db:
            if strategy=='native':
                return {r[0] for r in db.execute('SELECT evidence_id FROM visual_embeddings WHERE model=?',(model,))}
            return {r[0] for r in db.execute('SELECT evidence_id FROM embeddings WHERE strategy=? AND model=?',(strategy,model))}

    def storage(self):
        with self.connect() as db:
            return {'text_vector_bytes':db.execute('SELECT COALESCE(sum(length(vector)),0) FROM embeddings').fetchone()[0],
                    'visual_vector_bytes':db.execute('SELECT COALESCE(sum(length(vectors)),0) FROM visual_embeddings').fetchone()[0],
                    'lexical_content_bytes':db.execute('SELECT COALESCE(sum(length(CAST(content AS BLOB))),0) FROM lexical').fetchone()[0],
                    'sqlite_bytes':db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0]}
