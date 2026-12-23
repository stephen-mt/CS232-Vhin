from __future__ import annotations
import json, os, subprocess, sys, time
from pathlib import Path
from .ontology import resolve
from .store import new_id, write

def execute(cfg,profile,sql):
    if not sql.strip() or len(sql)>12000: raise ValueError("SQL must contain 1–12000 characters")
    paths=resolve(cfg,profile["datasets"])
    worker=Path(__file__).with_name("sql_worker.py")
    started=time.monotonic()
    try:
        proc=subprocess.run([sys.executable,str(worker)],input=json.dumps({"paths":paths,"sql":sql,"upstream":str(cfg.unity_root)}),
            text=True,capture_output=True,timeout=25,env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8","HOME":str(cfg.state)})
    except subprocess.TimeoutExpired: raise ValueError("Query exceeded the 25 second process deadline") from None
    if proc.returncode or len(proc.stdout.encode())>270*1024: raise ValueError("SQL worker failed or exceeded output limits")
    try: value=json.loads(proc.stdout)
    except ValueError: raise ValueError("SQL worker returned invalid output") from None
    if "error" in value: raise ValueError(str(value["error"])[:1000])
    item={"id":new_id(),"profile_id":profile["id"],"sql":sql,"datasets":list(paths),
          "elapsed_ms":round((time.monotonic()-started)*1000),"created_at":time.time(),**value}
    write(cfg.state/"results"/(item["id"]+".json"),item)
    return item
