"""One query per isolated process, reusing the pinned upstream SQL engine."""
from __future__ import annotations
import json, os, resource, sys

MAX_BYTES=256*1024
def main():
    # Bound this worker, not the API server. DuckDB also enforces its memory limit.
    if hasattr(os,"sched_getaffinity"):
        os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:2])
    resource.setrlimit(resource.RLIMIT_AS,(6*1024**3,6*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(20,21))
    request=json.load(sys.stdin)
    sys.path.insert(0,request["upstream"]+"/examples/knowledge-demo/eval")
    from sql_tool import SqlEngine
    from pathlib import Path
    engine=SqlEngine.from_paths({k:Path(v) for k,v in request["paths"].items()})
    try:
        # The upstream loader skips failed imports. A partial catalog could yield
        # misleading results; verify every expected registered table was loaded.
        loaded=engine.query("SELECT table_catalog, table_schema, table_name FROM information_schema.tables",max_rows=200)
        if "error" in loaded or not set(request["paths"]) <= {".".join(row) for row in loaded["rows"]}:
            print(json.dumps({"error":"One or more approved tables failed to load"}));return
        result=engine.query(request["sql"],max_rows=200)
        encoded=json.dumps(result,ensure_ascii=False,allow_nan=False)
        if len(encoded.encode())>MAX_BYTES:
            result={"error":"Query result exceeds the 256 KiB limit"}
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    finally: engine.close()
if __name__=="__main__":
    try: main()
    except Exception: print(json.dumps({"error":"SQL worker failed or returned an unsupported value"}))
