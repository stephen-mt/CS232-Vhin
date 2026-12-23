"""App-owned upload staging; actual dataset registration stays in Unity."""
from __future__ import annotations
import json,os,subprocess,sys
from pathlib import Path
from fastapi import UploadFile
from unitycatalog.knowledge.errors import KnowledgeApiError
from .ontology import client,IDENTIFIER_RE
from .store import new_id

MAX_UPLOAD=20*1024*1024
async def receive(file:UploadFile,path:Path):
    total=0
    with path.open("xb") as out:
        while chunk:=await file.read(256*1024):
            total+=len(chunk)
            if total>MAX_UPLOAD:
                raise ValueError("Upload exceeds 20 MiB")
            out.write(chunk)
    if not total: raise ValueError("Upload is empty")

def register(cfg,ident,folder,kind,label):
    worker=Path(__file__).with_name("upload_worker.py")
    try:
        r=subprocess.run([sys.executable,str(worker),str(folder/("input."+kind)),str(folder/"data.parquet"),kind],
            capture_output=True,text=True,timeout=30,env={"PATH":os.environ.get("PATH",""),"LANG":"C.UTF-8","HOME":str(cfg.state)})
    except subprocess.TimeoutExpired:raise ValueError("Dataset import timed out") from None
    if r.returncode:raise ValueError("Dataset worker failed")
    data=json.loads(r.stdout)
    if "error" in data:raise ValueError(data["error"])
    if not IDENTIFIER_RE.fullmatch(cfg.catalog) or not IDENTIFIER_RE.fullmatch(cfg.upload_schema):raise ValueError("Invalid configured upload namespace")
    admin=client(cfg,True)
    try:admin.create_schema(cfg.catalog,cfg.upload_schema,comment="Vhin user-uploaded datasets")
    except KnowledgeApiError as e:
        if e.status!=409 and "ALREADY_EXISTS" not in e.error_code:raise
    name="upload_"+ident[:16];full=f"{cfg.catalog}.{cfg.upload_schema}.{name}"
    admin.create_table({"name":name,"catalog_name":cfg.catalog,"schema_name":cfg.upload_schema,"table_type":"EXTERNAL",
        "data_source_format":"PARQUET","storage_location":folder.as_uri(),"comment":label,"columns":data["columns"]})
    # Grant only the demo/app principal, never anonymous or global access.
    for kind_,resource,privilege in [("schema",f"{cfg.catalog}.{cfg.upload_schema}","USE SCHEMA"),("table",full,"SELECT")]:
        admin.request("PATCH",f"/permissions/{kind_}/{resource}",json={"changes":[{"principal":cfg.analyst,"add":[privilege],"remove":[]}]})
    analyst=client(cfg)
    table=analyst.get_table(full)
    analyst.generate_temporary_table_credentials(table["table_id"],"READ")
    return {"id":full,"name":name,"row_count":data["row_count"],"columns":[{"name":x["name"],"type":x["type_text"]} for x in data["columns"]]}
