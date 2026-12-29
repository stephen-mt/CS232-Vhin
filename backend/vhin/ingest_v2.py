"""CPU Docling extraction + raster evidence. The worker never writes ontology.db."""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
import httpx
from PIL import Image,ImageOps
from .context import uid
from .provider import model_config

ONT=os.getenv("VHIN_ONTOLOGY_URL","http://ontology-mcp:8011")
UPLOADS=Path(os.getenv("VHIN_UPLOADS","/tmp/vhin-v2/uploads"))
EVIDENCE=Path(os.getenv("VHIN_EVIDENCE","/tmp/vhin-v2/evidence"))
Image.MAX_IMAGE_PIXELS=40_000_000

def normalized_bbox(coords,width,height,origin):
    if width<=0 or height<=0:raise ValueError("Invalid page dimensions")
    l,t,r,b=coords
    if origin=="BOTTOMLEFT":t,b=height-t,height-b
    elif origin!="TOPLEFT":raise ValueError("Unknown coordinate origin")
    x0,x1=sorted((l/width,r/width));y0,y1=sorted((t/height,b/height))
    result=[max(0,x0),max(0,y0),min(1,x1),min(1,y1)]
    if not (0<=result[0]<result[2]<=1 and 0<=result[1]<result[3]<=1):raise ValueError("Degenerate bounding box")
    return result

def crop_bounds(box,w,h,padding=4):
    import math
    return max(0,math.floor(box[0]*w)-padding),max(0,math.floor(box[1]*h)-padding),min(w,math.ceil(box[2]*w)+padding),min(h,math.ceil(box[3]*h)+padding)

def call(path,data=None):
    with httpx.Client(timeout=60,trust_env=False) as c:
        r=c.post(ONT+path,json=data);r.raise_for_status();return r.json()

def raster_only_evidence(raster,reason):
    """Real full-page evidence when native visual retrieval is enabled but
    layout analysis cannot produce reliable elements. No fabricated OCR text."""
    entries=[{"id":uid(),"page_num":n,"element_type":"page_image","bbox":[0,0,1,1],
        "page_width":w,"page_height":h,"page_image_path":name,"crop_image_path":None,
        "raw_text":"","table_markdown":None,"table_html":None,"summary":None,"vision_enriched":False}
        for n,(name,w,h) in sorted(raster.items())]
    return {"pages":len(raster),"evidence":entries,"processing":{"quality":"partial",
        "conversion_status":"raster_only","layout_failure":reason,"pages_with_evidence":len(entries),
        "elements":len(entries),"visual_elements":len(entries),"vision_attempted":0,"vision_enriched":0,
        "vision_enabled":False,"vision_missing":len(entries)}}

def extract(job):
    # Local recognition must not send usage telemetry. Explicitly configured
    # vision is the only supported external document processing call.
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    os.environ["DO_NOT_TRACK"]="1"
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    import pymupdf
    from .media_ingest import embedded_image_boxes, extend_linked_caption, enrich_visuals
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions,AcceleratorOptions,AcceleratorDevice
    from docling.document_converter import DocumentConverter,PdfFormatOption,ImageFormatOption
    from docling_core.types.doc import TableItem,PictureItem,TextItem
    ident=job["id"];root=EVIDENCE/ident
    if root.exists():shutil.rmtree(root)
    (root/"pages").mkdir(parents=True);(root/"crops").mkdir()
    mime=job["mime"];source=UPLOADS/ident
    ext={"application/pdf":".pdf","image/png":".png","image/jpeg":".jpg"}[mime]
    local=root/("source"+ext);shutil.copyfile(source,local)
    raster={}
    try:
        if mime=="application/pdf":
            with pymupdf.open(local) as pdf:
                if not 1<=len(pdf)<=60 or pdf.is_encrypted:raise ValueError("PDF must have 1–60 unencrypted pages")
                for i,page in enumerate(pdf,1):
                    # Docling uses upright page coordinates; raster is upright too.
                    scale=min(150/72,2200/max(page.rect.width,page.rect.height))
                    pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
                    name=f"{ident}/pages/page_{i}.png";pix.save(EVIDENCE/name)
                    raster[i]=(name,pix.width,pix.height)
        else:
            with Image.open(local) as src:
                img=ImageOps.exif_transpose(src).convert("RGB")
                # Feed Docling the identical upright raster it will cite.
                img.thumbnail((2200,2200));name=f"{ident}/pages/page_1.png";img.save(EVIDENCE/name)
                raster[1]=(name,img.width,img.height)
            local.unlink();local=root/"source.png";shutil.copyfile(EVIDENCE/name,local)
        opts=PdfPipelineOptions(do_ocr=True,do_table_structure=True,enable_remote_services=False,
            accelerator_options=AcceleratorOptions(num_threads=4,device=AcceleratorDevice.CPU),document_timeout=360)
        if os.getenv("VHIN_DOCLING_MODELS"):opts.artifacts_path=Path(os.environ["VHIN_DOCLING_MODELS"])
        if os.getenv("VHIN_OCR","on")=="off":opts.do_ocr=False
        native_enabled=os.getenv("VHIN_NATIVE_VISUAL","off")=="on"
        try:
            converter=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=opts),InputFormat.IMAGE:ImageFormatOption(pipeline_options=opts)})
            result=converter.convert(local,max_num_pages=60,max_file_size=20*1024*1024,raises_on_error=False)
            if result.status.value not in ("success","partial_success"):
                raise ValueError("Docling conversion: "+result.status.value)
        except Exception as exc:
            if not native_enabled:raise
            return raster_only_evidence(raster,type(exc).__name__)
        doc=result.document;entries=[];skipped={};vision_enabled=model_config()["vision"]
        fallback_count=caption_count=0
        def skip(reason):skipped[reason]=skipped.get(reason,0)+1
        for obj,_ in doc.iterate_items():
            if not isinstance(obj,(TableItem,PictureItem,TextItem)):continue
            kind=obj.label.value
            raw=getattr(obj,"text","") or ""
            if isinstance(obj,TableItem):
                # Text baseline gets cell text without the table structure.
                raw=" ".join(cell.text for cell in obj.data.table_cells if cell.text)
            md=obj.export_to_markdown(doc=doc)[:14000] if isinstance(obj,TableItem) else None
            html=obj.export_to_html(doc=doc)[:40000] if isinstance(obj,TableItem) else None
            prov=obj.prov or []
            # Do not attribute cross-page text or tables to the wrong page.
            if len({p.page_no for p in prov})!=1:skip("missing_or_cross_page_provenance");continue
            for p in prov[:1]:
                n=p.page_no
                if n not in raster or n not in doc.pages:skip("missing_page");continue
                name,w,h=raster[n];size=doc.pages[n].size;box=p.bbox
                if abs((size.width/size.height)/(w/h)-1)>.04:skip("geometry_mismatch");continue
                try:bbox=normalized_bbox((box.l,box.t,box.r,box.b),size.width,size.height,box.coord_origin.value)
                except ValueError:skip("invalid_bbox");continue
                eid=uid();crop=None
                if isinstance(obj,(TableItem,PictureItem)):
                    captions=[]
                    for ref in obj.captions:
                        try:caption=ref.resolve(doc)
                        except (KeyError,IndexError,ValueError,AttributeError):continue
                        for cp in getattr(caption,"prov",None) or []:
                            if cp.page_no != n:continue
                            c=cp.bbox
                            try:captions.append(normalized_bbox((c.l,c.t,c.r,c.b),size.width,size.height,c.coord_origin.value))
                            except ValueError:continue
                    expanded=extend_linked_caption(bbox,captions)
                    caption_count+=int(expanded!=bbox);bbox=expanded
                    crop=f"{ident}/crops/{eid}.png"
                    with Image.open(EVIDENCE/name) as im:im.crop(crop_bounds(bbox,w,h)).save(EVIDENCE/crop)
                entries.append({"id":eid,"page_num":n,"element_type":kind,"bbox":bbox,"page_width":w,"page_height":h,"page_image_path":name,"crop_image_path":crop,"raw_text":raw[:12000],"table_markdown":md,"table_html":html,"summary":None,"vision_enriched":False})
                if len(entries)>=1500:raise ValueError("Document exceeds 1500 evidence elements")
        # Independent, local recovery of placed raster images missed by layout.
        # Source boxes come from actual PDF placements, never a model's guess.
        if mime=="application/pdf":
            with pymupdf.open(local) as pdf:
                for n,page in enumerate(pdf,1):
                    name,w,h=raster[n]
                    existing=[e["bbox"] for e in entries if e["page_num"]==n and e["crop_image_path"]]
                    for bbox in embedded_image_boxes(page,existing):
                        if len(entries)>=1500:skip("embedded_image_limit");break
                        eid=uid();crop=f"{ident}/crops/{eid}.png"
                        with Image.open(EVIDENCE/name) as im:im.crop(crop_bounds(bbox,w,h)).save(EVIDENCE/crop)
                        entries.append({"id":eid,"page_num":n,"element_type":"picture","bbox":bbox,"page_width":w,"page_height":h,
                            "page_image_path":name,"crop_image_path":crop,"raw_text":"","table_markdown":None,"table_html":None,
                            "summary":None,"vision_enriched":False})
                        fallback_count+=1
        if not entries:
            if native_enabled:return raster_only_evidence(raster,"no_reliable_layout")
            raise ValueError("No evidence with reliable page coordinates")
        visual_count=sum(bool(e["crop_image_path"]) for e in entries)
        report={"vision_attempted":0,"vision_enriched":0,"vision_calls":0,"vision_retries":0,"vision_missing":visual_count,
                "vision_unenriched_reasons":{"vision_disabled":visual_count} if visual_count else {}}
        if vision_enabled:
            report=enrich_visuals(entries,EVIDENCE,batch_size=int(os.getenv("VHIN_VISION_BATCH_SIZE","4")),
                max_regions=int(os.getenv("VHIN_VISION_MAX_REGIONS","0")),time_budget=int(os.getenv("VHIN_VISION_TIME_BUDGET","480")))
            print(f"Vision: {report['vision_enriched']}/{visual_count} regions, {report['vision_calls']} calls, {report['vision_retries']} retries",flush=True)
        partial=result.status.value!="success" or bool(skipped) or (vision_enabled and report["vision_enriched"]<visual_count)
        return {"pages":len(raster),"evidence":entries,"processing":{"quality":"partial" if partial else "complete",
            "conversion_status":result.status.value,"pages_with_evidence":len({e["page_num"] for e in entries}),
            "elements":len(entries),"skipped":skipped,"visual_elements":visual_count,"vision_enabled":vision_enabled,
            "embedded_images_recovered":fallback_count,"linked_captions_included":caption_count,**report}}
    finally:local.unlink(missing_ok=True)

def main():
    if len(sys.argv)>1 and sys.argv[1]=="extract":
        job=json.loads(sys.argv[2]);output=Path(sys.argv[3])
        output.write_text(json.dumps(extract(job),ensure_ascii=False));return
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    active=None
    while True:
        try:
            job=call("/internal/jobs/claim")
            if not job:time.sleep(3);continue
            active=job["job_id"];out=Path("/tmp")/("vhin-"+active+".json")
            try:
                call(f"/internal/jobs/{active}/progress",{"progress":15,"stage":"Docling extraction"})
                subprocess.run([sys.executable,"-m","vhin.ingest_v2","extract",json.dumps(job),str(out)],check=True,timeout=int(os.getenv("VHIN_INGEST_TIMEOUT","1200")))
                call(f"/internal/jobs/{active}/progress",{"progress":90,"stage":"Persisting evidence"})
                call(f"/internal/jobs/{active}/complete",json.loads(out.read_text()))
            except Exception as e:
                call(f"/internal/jobs/{active}/fail",{"error":"Extraction failed: "+str(e)[:700]})
            finally:out.unlink(missing_ok=True);active=None
        except Exception as e:
            print("Ingestion service unavailable:",type(e).__name__,flush=True);time.sleep(5)
if __name__=="__main__":main()
