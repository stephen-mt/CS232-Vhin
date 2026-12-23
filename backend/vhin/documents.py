"""Original document storage, reviewed native source sync and page citations."""
from __future__ import annotations
import json,os,subprocess
from pathlib import Path
from .ontology import client,tables
from .store import read,write

def extract(cfg,ident,filename):
    folder=cfg.state/"documents"/ident
    output=folder/"extract.json"
    if not cfg.docling_python.is_file() or not cfg.docling_artifacts.is_dir(): raise ValueError("Install Docling and its PDF model artifacts first")
    worker=Path(__file__).with_name("docling_worker.py")
    env={"PATH":os.environ.get("PATH",""),"HOME":str(cfg.state),"LANG":"C.UTF-8","HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","HF_HUB_DISABLE_TELEMETRY":"1","DO_NOT_TRACK":"1"}
    try:
        with (folder/"extract.log").open("wb") as log:
            p=subprocess.run([str(cfg.docling_python),str(worker),str(folder/"original.pdf"),str(cfg.docling_artifacts),str(output)],
                timeout=150,stdout=log,stderr=subprocess.STDOUT,env=env)
    except subprocess.TimeoutExpired:raise ValueError("Docling PDF extraction timed out") from None
    if p.returncode or not output.is_file():raise ValueError("Docling extraction failed; see local document extraction log")
    data=json.loads(output.read_text())
    pages=data["pages"]
    record={"id":ident,"filename":filename,"status":"review_required","extraction_status":data["status"],
        "page_count":data["page_count"],"pages":pages,"source":None}
    write(cfg.state/"documents"/(ident+".json"),record)
    return record

def sync(cfg,ident,dataset_id):
    record=read(cfg.state/"documents",ident)
    if record["status"]=="synced":
        if record.get("dataset_id")!=dataset_id:raise ValueError("Document already linked to another dataset")
        return record
    if dataset_id not in {t["id"] for t in tables(cfg)}:raise ValueError("Link must refer to an authorized dataset")
    if record.get("extraction_status")!="success":raise ValueError("Only complete extraction can be synchronized")
    admin=client(cfg,True)
    name="Vhin PDF "+ident
    sources=[s for s in admin.list_sources() if s.get("display_name")==name]
    if len(sources)>1:raise ValueError("Duplicate native source identity")
    source=(sources[0] if sources else admin.create_source(name))["name"]
    items=[]
    # Each page is a separate stable native snippet, avoiding a separate index.
    for page in record["pages"]:
        n=page["page"]
        text="\n\n".join(b["text"] for b in page["blocks"])
        if len(text)>30000:raise ValueError("Page exceeds snippet size limit; review smaller PDF")
        url=f"http://127.0.0.1:{os.getenv('VHIN_API_PORT','8000')}/api/documents/{ident}/file#page={n}"
        items.append({"external_id":f"{ident}:page:{n}","snippet":{"display_name":f"{record['filename']} — page {n}",
            "body":text,"asset_links":[{"category":"SOURCE","asset_type":"ASSET_TYPE_EXTERNAL_URL","asset_id":url},{"category":"RELATED_ASSETS","asset_type":"ASSET_TYPE_UC_TABLE","asset_id":dataset_id}]}})
    run=admin.start_run(source)
    run_id=run["run_id"]
    results=admin.merge(source,run_id,items)
    if len(results)!=len(items) or any(r.get("outcome") not in {"CREATED","REPLACED","UNCHANGED","STALE"} for r in results):
        raise ValueError("Native sync merge failed; run was not finalized")
    finished=admin.finish_run(source,run_id)
    if finished.get("state")!="FINISHED":raise ValueError("Native sync did not finish")
    record.update(status="synced",source=source,dataset_id=dataset_id,sync_state=finished["state"])
    write(cfg.state/"documents"/(ident+".json"),record)
    return record
