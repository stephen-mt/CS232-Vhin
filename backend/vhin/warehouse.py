"""Read-only snapshot execution. Parsing is not the only security boundary."""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import os
import re
import threading
import time
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal
import duckdb
import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from .publication import combined_manifest, publication_root, quoted

SAFE_FUNCTIONS = set("""ABS AVG COUNT SUM MIN MAX MEDIAN STDDEV STDDEV_POP STDDEV_SAMP VARIANCE VAR_POP VAR_SAMP
AND OR NOT ROUND FLOOR CEIL CEILING SQRT POWER POW LN LOG LOG10 SIGN MOD COALESCE NULLIF IF CASE CAST TRY_CAST
LOWER UPPER LENGTH CHAR_LENGTH TRIM LTRIM RTRIM SUBSTRING LEFT RIGHT CONCAT REPLACE
DATE_TRUNC TIMESTAMP_TRUNC DATE_PART EXTRACT DATE_DIFF DATEDIFF DATE_ADD DATE_SUB DATE_ADD_INTERVAL
YEAR MONTH DAY QUARTER WEEK CURRENT_DATE CURRENT_TIMESTAMP STRFTIME STRPTIME
ROW_NUMBER RANK DENSE_RANK LAG LEAD FIRST_VALUE LAST_VALUE NTILE PERCENT_RANK CUME_DIST
GREATEST LEAST BOOL_AND BOOL_OR COUNT_IF APPROX_DISTINCT APPROX_COUNT_DISTINCT
TIME_TO_STR STR_TO_TIME DATE_TO_DI DATE_FROM_PARTS TRY_CAST ANY_VALUE
""".split())
IDENT = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
ROOTS = (exp.Select, exp.Union, exp.Intersect, exp.Except)
MAX_ROWS=500
MAX_BYTES=512_000

def guard(sql: str, tables: list[str]) -> tuple[str,list[str]]:
    if len(sql)>18000: raise ValueError("SQL too long")
    try: trees=sqlglot.parse(sql,read="duckdb")
    except sqlglot.errors.SqlglotError as e: raise ValueError("Unable to parse DuckDB SQL") from e
    if len(trees)!=1 or not isinstance(trees[0], ROOTS): raise ValueError("Exactly one SELECT/set query is required")
    tree=trees[0]
    used=set()
    for node in tree.walk():
        if isinstance(node,(exp.Command,exp.Into,exp.Lateral,exp.Unnest,exp.Pivot,exp.Dot)):
            raise ValueError("Unsupported query construct")
        if isinstance(node,exp.Func):
            name=node.name.upper() if isinstance(node,exp.Anonymous) else node.sql_name().upper()
            if name not in SAFE_FUNCTIONS: raise ValueError("Function not allowed: "+name)
        if isinstance(node,exp.Table) and not isinstance(node.this,exp.Identifier):
            raise ValueError("Table functions are forbidden")
    seen=set()
    for scope in traverse_scope(tree):
        try: sources=scope.selected_sources
        except sqlglot.errors.OptimizeError as e: raise ValueError("Invalid table aliases") from e
        for _,(node,source) in sources.items():
            if isinstance(node,exp.Table): seen.add(id(node))
            if isinstance(source,exp.Table):
                if source.catalog or source.db not in ("","main"):
                    raise ValueError("Only main snapshot tables are allowed")
                name=source.name.lower()
                if name not in tables: raise ValueError("Table outside agent scope: "+name)
                used.add(name)
    if any(id(t) not in seen for t in tree.find_all(exp.Table)):
        raise ValueError("Unsupported table reference")
    if not used: raise ValueError("Query must read an approved dataset")
    return tree.sql(dialect="duckdb"),sorted(used)

def scalar(value):
    if value is None or isinstance(value,(str,bool)): return value
    if isinstance(value,int): return value if abs(value)<=2**53-1 else str(value)
    if isinstance(value,float): return value if math.isfinite(value) else None
    if isinstance(value,Decimal):
        # preserve precise monetary values if binary float would change value
        f=float(value)
        return f if math.isfinite(f) and Decimal(str(f))==value else str(value)
    if isinstance(value,(date,datetime)): return value.isoformat()
    return str(value)[:4000]

def _execute(path,sql,params,used,send,published=None):
    try:
        config={"enable_external_access":"false","autoload_known_extensions":"false","autoinstall_known_extensions":"false","allow_community_extensions":"false","threads":"2","memory_limit":"512MB","preserve_insertion_order":"false","temp_directory":"/tmp/vhin-duckdb","max_temp_directory_size":"512MB"}
        if published and set(used)&set(published):
            # Attach trusted local immutable files before disabling filesystem
            # access. Only the guarded, approved main views are exposed to SQL.
            config["enable_external_access"]="true"
            conn=duckdb.connect(":memory:",config=config)
            aliases={}
            for table in used:
                source=published.get(table,str(path))
                if source not in aliases:
                    alias=f"source_{len(aliases)}"
                    conn.execute("ATTACH '"+source.replace("'","''")+"' AS "+alias+" (READ_ONLY)")
                    aliases[source]=alias
                conn.execute(f"CREATE VIEW {quoted(table)} AS SELECT * FROM {aliases[source]}.main.{quoted(table)}")
            conn.execute("SET enable_external_access=false")
        else:
            conn=duckdb.connect(str(path),read_only=True,config=config)
        conn.execute("SET lock_configuration=true")
        start=time.monotonic()
        cursor=conn.execute(f"SELECT * FROM ({sql}) AS vhin_result LIMIT {MAX_ROWS+1}",params)
        cols=[x[0] for x in cursor.description]
        if len(cols)>100: raise ValueError("At most 100 result columns")
        rows=[]; size=0; truncated=False
        while row:=cursor.fetchone():
            if len(rows)>=MAX_ROWS: truncated=True; break
            row=[scalar(x) for x in row]
            encoded=json.dumps(row,ensure_ascii=False,allow_nan=False).encode()
            if len(encoded)>MAX_BYTES-size: truncated=True; break
            rows.append(row);size+=len(encoded)
        stats=[]
        warnings=[]
        for i,name in enumerate(cols):
            vals=[r[i] for r in rows]; nums=[v for v in vals if isinstance(v,(int,float)) and not isinstance(v,bool)]
            stats.append({"column":name,"null_count":sum(v is None for v in vals),"min":min(nums,default=None),"max":max(nums,default=None)})
            if rows and all(v is None for v in vals): warnings.append("all_null_column:"+name)
        if not rows: warnings.append("zero_rows")
        if len(used)>1: warnings.append("multi_table_query: verify join grain; fanout not proven")
        if truncated: warnings.append("result_limited")
        conn.close()
        send.send({"columns":cols,"rows":rows,"row_count":len(rows),"truncated":truncated,"execution_ms":round((time.monotonic()-start)*1000),"column_stats":stats,"sanity_warnings":warnings,"tables":used})
    except Exception as e:
        send.send({"error":str(e)[:700],"error_type":"execution"})
    finally: send.close()

def execute(path,sql,allowed,params=None,timeout=10,published=None):
    sql,used=guard(sql,allowed)
    ctx=mp.get_context("spawn"); recv,send=ctx.Pipe(duplex=False)
    proc=ctx.Process(target=_execute,args=(path,sql,params or [],used,send,published))
    proc.start();send.close()
    try:
        if not recv.poll(timeout): return {"error":"Query exceeded wall-clock limit","error_type":"timeout"}
        try: return recv.recv()
        except EOFError: return {"error":"Query worker exited without a result","error_type":"execution"}
    finally:
        recv.close();proc.join(.1)
        if proc.is_alive(): proc.terminate();proc.join(.5)
        if proc.is_alive(): proc.kill();proc.join()
        proc.close()

def snapshot():
    path=Path(os.getenv("VHIN_SNAPSHOT_DIR","/opt/demo"))
    data=json.loads((path/"manifest.json").read_text())
    if not (path/"snapshot.duckdb").is_file(): raise ValueError("Snapshot missing")
    merged, mapping=combined_manifest(publication_root(),data)
    return path,merged,mapping

def manifest():
    path,data,_=snapshot();return path,data

class Query(BaseModel):
    sql: str=Field(max_length=18000)
    allowed: list[str]=Field(max_length=64)
    params: list[str|int|float|bool|None]=Field(default_factory=list,max_length=100)
    expected_snapshot_id: str|None=None

app=FastAPI(title="Vhin read-only warehouse")
slots=threading.BoundedSemaphore(2)
@app.get("/health")
def health():
    _,m=manifest();return {"ready":True,"snapshot_id":m["snapshot_id"]}
@app.get("/manifest")
def get_manifest():
    return manifest()[1]
@app.post("/execute")
def run(q:Query):
    path,m,published=snapshot()
    if q.expected_snapshot_id is not None and q.expected_snapshot_id!=m["snapshot_id"]:
        raise HTTPException(409,"Snapshot changed; refresh the ontology before executing")
    if not set(q.allowed).issubset(m["tables"]): raise HTTPException(400,"Unregistered dataset")
    if not slots.acquire(blocking=False): raise HTTPException(429,"Query worker busy")
    try:
        result=execute(path/"snapshot.duckdb",q.sql,q.allowed,q.params,timeout=float(os.getenv("VHIN_SQL_TIMEOUT","10")),published=published)
        return result | {"snapshot_id":m["snapshot_id"],"last_updated_at":m["last_updated_at"],"sql":q.sql}
    except ValueError as e: raise HTTPException(400,str(e)) from e
    finally: slots.release()
