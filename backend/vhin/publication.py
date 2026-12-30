"""Publish immutable, typed DuckDB data and field-level provenance.

The API writes files; the existing SQL worker mounts the same volume read only.
The JSON manifest is the atomic publication marker. Never modify a base snapshot.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re

import duckdb

from .documents import dump, now
from .extraction import ExtractionRequest, SQL_TYPES, verify_record, get_run, review_record

RUN_ID = re.compile(r"^[0-9a-f]{32}$")
TABLE_NAME = re.compile(r"^extracted_[a-z][a-z0-9_]{0,47}_[0-9a-f]{12}(?:_evidence)?$")
MAX_PUBLICATIONS = 32


def publication_root():
    return Path(os.getenv("VHIN_PUBLICATIONS", "/tmp/vhin-v3/publications"))


def quoted(name):
    # Identifiers are controlled by validated schema or snapshot metadata.
    return '"' + str(name).replace('"','""') + '"'


def read_publication(root, ident):
    if not RUN_ID.fullmatch(ident):
        raise ValueError("Invalid publication ID")
    marker = root / (ident+".json")
    if not marker.is_file():
        return None
    record = json.loads(marker.read_text(encoding="utf-8"))
    if record.get("id") != ident or not (root/(ident+".duckdb")).is_file():
        raise ValueError("Publication file is incomplete")
    tables = record.get("tables",{})
    if len(tables)!=2 or any(not TABLE_NAME.fullmatch(n) or not n.removesuffix("_evidence").endswith("_"+ident[:12]) for n in tables):
        raise ValueError("Invalid publication schema")
    return record


def records(root):
    if not root.is_dir():
        return []
    return [read_publication(root,p.stem) for p in sorted(root.glob("*.json")) if RUN_ID.fullmatch(p.stem)]


def _profile(conn, name, description, grain, key, sources, run_id, provenance_table, field_descriptions):
    columns=[]
    for _,col,typ,*_ in conn.execute(f"PRAGMA table_info({quoted(name)})").fetchall():
        sql_col=quoted(col)
        nulls,distinct,total=conn.execute(f"SELECT count(*)-count({sql_col}),count(distinct {sql_col}),count(*) FROM {quoted(name)}").fetchone()
        # Avoid advertising actual source excerpts and financial values as sample data.
        columns.append({"name":col,"type":typ,"distinct_count":distinct,"null_rate":nulls/total if total else 0,
                        "values":[],"values_complete":False,"description":field_descriptions.get(col,"")})
    return {"row_count":total,"columns":columns,"description":description,"grain":grain,"key":key,
            "source_document_ids":sources,"publication_id":run_id,"provenance_table":provenance_table}


def publish(root, run, store):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    ident=run if isinstance(run,str) else run["id"]
    if not RUN_ID.fullmatch(ident):raise ValueError("Invalid publication ID")
    # Existing publication is immutable. Concurrent clicks return same tables.
    with (root/".publish.lock").open("a+b") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        existing=read_publication(root,ident)
        if existing:return existing
        if isinstance(run,str):run=get_run(store,ident)
        if run["status"]!="completed":raise ValueError("Complete extraction before publishing")
        request=ExtractionRequest.model_validate(run["request"])
        accepted=[r for r in run["rows"] if r.get("review_decision")=="include"]
        if any(r["status"]=="accepted" and not r.get("review_decision") for r in run["rows"]):
            raise ValueError("Review each source-matched record before publishing")
        if not accepted:raise ValueError("No reviewed records selected for publication")
        if any(r["status"]!="accepted" for r in accepted):raise ValueError("Cannot publish invalid records")
        if len(records(root))>=MAX_PUBLICATIONS:
            raise ValueError("Local workspace publication limit reached (32 datasets)")
        for row in accepted:
            verify_record(store, request, row)
        name=f"extracted_{request.name}_{ident[:12]}"
        evidence=name+"_evidence"
        temp=root/(f".{ident}.tmp.duckdb")
        target=root/(ident+".duckdb")
        marker=root/(ident+".json")
        marker_tmp=root/(f".{ident}.tmp.json")
        temp.unlink(missing_ok=True)
        temp.with_suffix(temp.suffix+".wal").unlink(missing_ok=True)
        conn=duckdb.connect(str(temp),config={"enable_external_access":"false","autoload_known_extensions":"false","autoinstall_known_extensions":"false","threads":"2","memory_limit":"256MB"})
        try:
            cols=[f'{quoted(f.name)} {SQL_TYPES[f.type]}' for f in request.fields]
            conn.execute(f'CREATE TABLE {quoted(name)} (document_id VARCHAR PRIMARY KEY, source_sha256 VARCHAR NOT NULL, filename VARCHAR NOT NULL, '+", ".join(cols)+')')
            conn.execute(f'CREATE TABLE {quoted(evidence)} (document_id VARCHAR, field_name VARCHAR, evidence_id VARCHAR, page INTEGER, bbox VARCHAR, representation VARCHAR, source_quote VARCHAR, source_literal VARCHAR, validation_status VARCHAR, source_sha256 VARCHAR, review_status VARCHAR, reviewed_at VARCHAR, PRIMARY KEY(document_id,field_name))')
            for row in accepted:
                cells={f["name"]:f for f in row["fields"]}
                values=[row["document_id"],row["source_sha256"],row["filename"],*[cells[f.name]["value"] for f in request.fields]]
                conn.execute(f'INSERT INTO {quoted(name)} VALUES ('+",".join("?" for _ in values)+")",values)
                for f in request.fields:
                    cell=cells[f.name];source=cell.get("source") or {}
                    if source:
                        conn.execute(f'INSERT INTO {quoted(evidence)} VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                                     [row["document_id"],f.name,source["evidence_id"],source["page"],dump(source["bbox"]),
                                      source["representation"],source["quote"],source["literal"],cell["status"],row["source_sha256"],"corrected" if row.get("review_corrected") else "included",row["reviewed_at"]])
            source_ids=[r["document_id"] for r in accepted]
            tables={
                name:_profile(conn,name,"User-reviewed schema extraction. Values match recorded source representations; semantic correctness is not guaranteed.","One accepted record per source document",["document_id"],source_ids,ident,evidence,{f.name:f.description for f in request.fields}),
                evidence:_profile(conn,evidence,"Field-level source quotes and validation status. Visual transcription is model-generated; inspect original pixels before relying on it.","One source citation per non-null extracted field",["document_id","field_name"],source_ids,ident,evidence,{})
            }
            conn.execute("CHECKPOINT")
        finally:
            conn.close()
        record={"id":ident,"name":request.name,"table":name,"evidence_table":evidence,"published_at":now(),
                "accepted":len(accepted),"rejected":len(run["rows"])-len(accepted),"model":run["model"],"tables":tables,
                "reviewed_records":len(accepted),"corrected_records":sum(bool(r.get("review_corrected")) for r in accepted),
                "visual_fields":sum(f["status"]=="visual_transcription" for row in accepted for f in row["fields"])}
        # The file is complete before the marker becomes visible to a reader.
        os.replace(temp,target)
        marker_tmp.write_text(dump(record),encoding="utf-8")
        os.replace(marker_tmp,marker)
        return record


def review(root, store, ident, document_id, request):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with (root/".publish.lock").open("a+b") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if read_publication(root,ident):raise ValueError("Published datasets are immutable; start a new extraction to revise them")
        return review_record(store,ident,document_id,request)


def combined_manifest(root, base):
    """Create a stable combined identity and file mapping for the SQL worker."""
    pubs=records(root)
    if not pubs:return base,{}
    tables=dict(base["tables"]);mapping={}
    for pub in pubs:
        for name,meta in pub["tables"].items():
            if name in tables:
                raise ValueError("Published table name conflicts with snapshot")
            tables[name]=meta
            mapping[name]=str(root/(pub["id"]+".duckdb"))
    identity=hashlib.sha256(dump([base["snapshot_id"],[(p["id"],p["published_at"]) for p in pubs]]).encode()).hexdigest()
    return base|{"base_snapshot_id":base["snapshot_id"],"snapshot_id":identity,"tables":tables,
                 "last_updated_at":max([base.get("last_updated_at",""),*[p["published_at"] for p in pubs]])},mapping
