"""Isolated Docling/OCR and raster extraction; explicit optional Gemini enrichment."""
from __future__ import annotations
import json
import hashlib
import os
import shutil
import subprocess
import sys
import time
import threading
import math
from pathlib import Path
from PIL import Image,ImageOps
from .documents import uid, DocumentStore, ID
from .processing import validate_method
from .volume import VOLUME, export_document
from .extraction import recover_runs, claim_run, process_run
from . import classification

UPLOADS=Path(os.getenv("VHIN_UPLOADS","/tmp/vhin-v3/uploads"))
EVIDENCE=Path(os.getenv("VHIN_EVIDENCE","/tmp/vhin-v3/evidence"))
Image.MAX_IMAGE_PIXELS=40_000_000

class SourceInputError(ValueError):
    """Safe, actionable messages about the user-provided source."""

def normalized_bbox(coords,width,height,origin):
    if not all(math.isfinite(x) and x>0 for x in (width,height)):raise ValueError("Invalid page dimensions")
    l,t,r,b=coords
    if not all(math.isfinite(x) for x in coords):raise ValueError("Invalid bounding box coordinates")
    if origin=="BOTTOMLEFT":t,b=height-t,height-b
    elif origin!="TOPLEFT":raise ValueError("Unknown coordinate origin")
    x0,x1=sorted((l/width,r/width));y0,y1=sorted((t/height,b/height))
    result=[max(0,x0),max(0,y0),min(1,x1),min(1,y1)]
    if not (0<=result[0]<result[2]<=1 and 0<=result[1]<result[3]<=1):raise ValueError("Degenerate bounding box")
    return result

def crop_bounds(box,w,h,padding=4):
    import math
    return max(0,math.floor(box[0]*w)-padding),max(0,math.floor(box[1]*h)-padding),min(w,math.ceil(box[2]*w)+padding),min(h,math.ceil(box[3]*h)+padding)

def page_anchors(raster):
    return [{"id":uid(),"page_num":n,"element_type":"page_image","bbox":[0,0,1,1],
             "page_width":w,"page_height":h,"page_image_path":name,"crop_image_path":None,
             "raw_text":"","table_markdown":None,"table_html":None,"summary":None,"vision_enriched":False}
            for n,(name,w,h) in sorted(raster.items())]

def extract(job):
    # Local recognition must not send usage telemetry. Explicitly configured
    # vision is the only supported external document processing call.
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    os.environ["DO_NOT_TRACK"]="1"
    import pymupdf
    strategy=job.get("strategy","layout")
    validate_method(strategy,job["mime"])
    started=time.perf_counter()
    ident=job["id"]
    if not ID.fullmatch(ident):raise ValueError("Invalid document ID")
    source=UPLOADS/ident
    root=EVIDENCE/ident
    if root.exists():shutil.rmtree(root)
    (root/"pages").mkdir(parents=True);(root/"crops").mkdir()
    mime=job["mime"];source=UPLOADS/ident
    ext={"application/pdf":".pdf","image/png":".png","image/jpeg":".jpg"}[mime]
    local=root/("source"+ext)
    raster={}
    try:
        if not source.is_file():raise SourceInputError("Original file is missing. Upload the same file again, then retry.")
        shutil.copyfile(source,local)
        if job.get("sha256"):
            with local.open("rb") as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=job["sha256"]:raise SourceInputError("Original source changed after upload. Restore the original bytes before retrying.")
        if mime=="application/pdf":
            with pymupdf.open(local) as pdf:
                if not 1<=len(pdf)<=60 or pdf.is_encrypted:raise SourceInputError("PDF must have 1–60 unencrypted pages")
                for i,page in enumerate(pdf,1):
                    # Docling uses upright page coordinates; raster is upright too.
                    if not all(math.isfinite(x) and x>0 for x in (page.rect.width,page.rect.height)):raise SourceInputError("PDF contains invalid page dimensions")
                    scale=min(150/72,2200/max(page.rect.width,page.rect.height))
                    pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
                    name=f"{ident}/pages/page_{i}.png";pix.save(EVIDENCE/name)
                    raster[i]=(name,pix.width,pix.height)
        else:
            with Image.open(local) as src:
                if src.width*src.height>Image.MAX_IMAGE_PIXELS:raise SourceInputError("Image exceeds the 40 megapixel limit")
                img=ImageOps.exif_transpose(src).convert("RGB")
                # Feed Docling the identical upright raster it will cite.
                img.thumbnail((2200,2200));name=f"{ident}/pages/page_1.png";img.save(EVIDENCE/name)
                raster[1]=(name,img.width,img.height)
            local.unlink();local=root/"source.png";shutil.copyfile(EVIDENCE/name,local)
        raster_seconds=time.perf_counter()-started
        anchors=page_anchors(raster)
        if strategy=="raster":
            return {"pages":len(raster),"evidence":anchors,"processing":{"quality":"complete",
                "strategy":strategy,"parser":"PyMuPDF / Pillow","ocr_mode":"disabled","raster_seconds":round(raster_seconds,4),"asset_bytes":sum(p.stat().st_size for folder in ("pages","crops") for p in (root/folder).glob("*.png")),"layout_seconds":0,"vision_seconds":0,
                "elapsed_seconds":round(time.perf_counter()-started,4),"elements":0,"pages_with_evidence":len(raster),
                "visual_elements":0,"vision_attempted":0,"vision_enriched":0,"vision_enabled":False}}
        if strategy=="pdf_text":
            # Native PDF text blocks. These are not inferred tables or OCR output.
            # PyMuPDF coordinates are unrotated; transform to the upright page.
            started_text=time.perf_counter();entries=[];skipped=0
            with pymupdf.open(local) as pdf:
                for n,page in enumerate(pdf,1):
                    name,w,h=raster[n]
                    for block in page.get_text("blocks",sort=True):
                        if block[6]!=0 or not block[4].strip():continue
                        if len(entries)>=1500:raise ValueError("Document exceeds 1500 evidence elements")
                        rect=pymupdf.Rect(block[:4])*page.rotation_matrix
                        try:bbox=normalized_bbox(tuple(rect),page.rect.width,page.rect.height,"TOPLEFT")
                        except ValueError:skipped+=1;continue
                        raw=block[4].strip()
                        if len(raw)>12000:skipped+=1
                        entries.append({"id":uid(),"page_num":n,"element_type":"text","bbox":bbox,
                            "page_width":w,"page_height":h,"page_image_path":name,"crop_image_path":None,
                            "raw_text":raw[:12000],"table_markdown":None,"table_html":None,
                            "summary":None,"vision_enriched":False})
            if not entries:raise SourceInputError("PDF has no usable embedded text; choose OCR or raster")
            with_text=len({e["page_num"] for e in entries})
            return {"pages":len(raster),"evidence":entries+anchors,"processing":{
                "quality":"partial" if skipped or with_text<len(raster) else "complete",
                "strategy":strategy,"ocr_mode":"disabled","parser":"PyMuPDF text blocks",
                "raster_seconds":round(raster_seconds,4),"layout_seconds":0,"vision_seconds":0,
                "text_seconds":round(time.perf_counter()-started_text,4),
                "elapsed_seconds":round(time.perf_counter()-started,4),
                "asset_bytes":sum(p.stat().st_size for p in (root/"pages").glob("*.png")),
                "elements":len(entries),"pages_with_evidence":with_text,"pages_without_text":len(raster)-with_text,
                "skipped_text_blocks":skipped,"visual_elements":0,"vision_attempted":0,
                "vision_enriched":0,"vision_enabled":False}}
        import onnxruntime
        onnxruntime.disable_telemetry_events()
        from .media_ingest import embedded_image_boxes, extend_linked_caption, enrich_visuals, bbox_union
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions,AcceleratorOptions,AcceleratorDevice,RapidOcrOptions
        from docling.document_converter import DocumentConverter,PdfFormatOption,ImageFormatOption
        from docling_core.types.doc import TableItem,PictureItem,TextItem
        layout_started=time.perf_counter()
        opts=PdfPipelineOptions(do_ocr=True,do_table_structure=True,enable_remote_services=False,
            accelerator_options=AcceleratorOptions(num_threads=4,device=AcceleratorDevice.CPU),document_timeout=360)
        if os.getenv("VHIN_DOCLING_MODELS"):opts.artifacts_path=Path(os.environ["VHIN_DOCLING_MODELS"])
        if strategy=="ocr":
            opts.ocr_options=RapidOcrOptions(force_full_page_ocr=True)
        elif os.getenv("VHIN_OCR","on")=="off":
            opts.do_ocr=False
        ocr_mode="full_page" if strategy=="ocr" else "auto" if opts.do_ocr else "disabled"
        converter=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=opts),InputFormat.IMAGE:ImageFormatOption(pipeline_options=opts)})
        result=converter.convert(local,max_num_pages=60,max_file_size=20*1024*1024,raises_on_error=False)
        if result.status.value not in ("success","partial_success"):
            raise ValueError("Docling conversion: "+result.status.value)
        doc=result.document;entries=[];skipped={};vision_enabled=strategy=="vision"
        fallback_count=caption_count=0
        def skip(reason):skipped[reason]=skipped.get(reason,0)+1
        for obj,_ in doc.iterate_items():
            if not isinstance(obj,(TableItem,PictureItem,TextItem)):continue
            kind=obj.label.value
            raw=getattr(obj,"text","") or ""
            if isinstance(obj,TableItem):
                # Text baseline gets cell text without the table structure.
                raw=" ".join(cell.text for cell in obj.data.table_cells if cell.text)
            md=obj.export_to_markdown(doc=doc) if isinstance(obj,TableItem) else None
            html=obj.export_to_html(doc=doc) if isinstance(obj,TableItem) else None
            if len(raw)>12000:skip("truncated_text")
            # An incomplete Markdown/HTML table can misrepresent its cells.
            # Keep the full representation or explicitly mark it unavailable.
            if md and len(md)>14000:md=None;skip("table_markdown_limit")
            if html and len(html)>40000:html=None;skip("table_html_limit")
            prov=obj.prov or []
            # Do not attribute cross-page text or tables to the wrong page.
            if len({p.page_no for p in prov})!=1:skip("missing_or_cross_page_provenance");continue
            for p in prov[:1]:
                n=p.page_no
                if n not in raster or n not in doc.pages:skip("missing_page");continue
                name,w,h=raster[n];size=doc.pages[n].size
                if abs((size.width/size.height)/(w/h)-1)>.04:skip("geometry_mismatch");continue
                try:
                    boxes=[normalized_bbox((item.bbox.l,item.bbox.t,item.bbox.r,item.bbox.b),size.width,size.height,item.bbox.coord_origin.value) for item in prov]
                    bbox=boxes[0]
                    for box in boxes[1:]:bbox=bbox_union(bbox,box)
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
            raise ValueError("No evidence with reliable page coordinates")
        visual_count=sum(bool(e["crop_image_path"]) for e in entries)
        report={"vision_attempted":0,"vision_enriched":0,"vision_calls":0,"vision_retries":0,"vision_missing":visual_count,
                "vision_unenriched_reasons":{"vision_disabled":visual_count} if visual_count else {}}
        layout_seconds=time.perf_counter()-layout_started
        vision_started=time.perf_counter()
        if vision_enabled:
            report=enrich_visuals(entries,EVIDENCE,batch_size=int(os.getenv("VHIN_VISION_BATCH_SIZE","4")),
                max_regions=int(os.getenv("VHIN_VISION_MAX_REGIONS","0")),time_budget=int(os.getenv("VHIN_VISION_TIME_BUDGET","480")))
            print(f"Vision: {report['vision_enriched']}/{visual_count} regions, {report['vision_calls']} calls, {report['vision_retries']} retries",flush=True)
        if len({e["page_num"] for e in entries})<len(raster):skip("pages_without_regions")
        partial=result.status.value!="success" or bool(skipped) or (vision_enabled and report["vision_enriched"]<visual_count)
        return {"pages":len(raster),"evidence":entries+anchors,"processing":{"quality":"partial" if partial else "complete",
            "strategy":strategy,"raster_seconds":round(raster_seconds,4),"asset_bytes":sum(p.stat().st_size for folder in ("pages","crops") for p in (root/folder).glob("*.png")),"layout_seconds":round(layout_seconds,4),"vision_seconds":round(time.perf_counter()-vision_started,4) if vision_enabled else 0,"elapsed_seconds":round(time.perf_counter()-started,4),
            "parser":"Docling","ocr_mode":ocr_mode,"conversion_status":result.status.value,"pages_with_evidence":len({e["page_num"] for e in entries}),
            "elements":len(entries),"skipped":skipped,"visual_elements":visual_count,"vision_enabled":vision_enabled,
            "embedded_images_recovered":fallback_count,"linked_captions_included":caption_count,**report}}
    except Image.DecompressionBombError as exc:raise SourceInputError("Image exceeds the 40 megapixel limit") from exc
    finally:local.unlink(missing_ok=True)

def heartbeat_loop(store, stop):
    while not stop.wait(5):
        try:store.heartbeat()
        except Exception as exc:print("Ingestion heartbeat failed: "+type(exc).__name__,flush=True)

def main():
    if len(sys.argv)>1 and sys.argv[1]=="extract":
        job=json.loads(sys.argv[2]);output=Path(sys.argv[3])
        try:output.write_text(json.dumps(extract(job),ensure_ascii=False))
        except Exception as exc:
            # Do not expose provider credentials or full subprocess arguments to the UI.
            output.write_text(json.dumps({"error_type":type(exc).__name__,"user_error":str(exc) if isinstance(exc,SourceInputError) else None}))
            raise
        return
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    store=DocumentStore(os.getenv("VHIN_DOCUMENT_DB","/tmp/vhin-v3/documents.db"))
    store.recover()  # Compose runs one worker.
    recover_runs(store)
    classification.recover_runs(store)
    store.heartbeat()
    threading.Thread(target=heartbeat_loop,args=(store,threading.Event()),daemon=True).start()
    while True:
        kind=store.next_job_kind()
        if kind=="extraction":
            run=claim_run(store)
            if run:process_run(store,run,max_documents=1)
            continue
        if kind=="classification":
            run=classification.claim_run(store)
            if run:classification.process_run(store,run,max_documents=1)
            continue
        job=store.claim() if kind=="document" else None
        if not job:
            time.sleep(2)
            continue
        ident=job["id"];out=Path("/tmp")/("vhin-"+ident+".json")
        try:
            store.progress(ident,"Rasterizing and extracting",15)
            subprocess.run([sys.executable,"-m","vhin.ingest_v2","extract",json.dumps(job),str(out)],
                           check=True,timeout=int(os.getenv("VHIN_INGEST_TIMEOUT","1200")))
            store.progress(ident,"Indexing evidence",90)
            extracted=json.loads(out.read_text())
            anchors=[e["page_num"] for e in extracted["evidence"] if e["element_type"]=="page_image"]
            if sorted(anchors)!=list(range(1,extracted["pages"]+1)):raise ValueError("Incomplete original page anchors")
            store.complete(ident,extracted)
            # Export only persisted, validated evidence. Failure is independent
            # of successful extraction and can be retried from the library.
            try:
                export=export_document(VOLUME,EVIDENCE,store,ident)
            except Exception as exc:
                export={"status":"failed","error":type(exc).__name__}
                print(f"Markdown export failed for {ident}: {type(exc).__name__}",flush=True)
            store.record_export(ident,export)
        except Exception as exc:
            if isinstance(exc,subprocess.TimeoutExpired):message="Processing exceeded the configured ingestion timeout."
            elif out.exists():
                try:
                    failure=json.loads(out.read_text());kind=failure.get("error_type",type(exc).__name__);reason=failure.get("user_error")
                except (OSError,ValueError,AttributeError):kind=type(exc).__name__;reason=None
                message=reason or "Extraction failed ("+kind+"). Check parser checkpoints, model quota and worker logs."
            else:message="Extraction failed ("+type(exc).__name__+"). Check worker logs."
            store.fail(ident,message)
        finally:out.unlink(missing_ok=True)

if __name__=="__main__":main()
