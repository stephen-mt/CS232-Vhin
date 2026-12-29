"""Bounded source inbox and portable, evidence-based Markdown output."""
from __future__ import annotations
import hashlib
import html
import io
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time

from .documents import ID
from .processing import methods

MAX_BYTES = 20*1024*1024
MIMES = {".pdf":"application/pdf",".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg"}
VOLUME = Path(os.getenv("VHIN_VOLUME","/tmp/vhin-v3/volume"))


def source_name(name):
    if not isinstance(name,str) or not name or len(name)>200 or name in (".","..") or name.startswith(".") or "/" in name or "\\" in name or any(ord(c)<32 for c in name):
        raise ValueError("Choose a file directly inside the volume inbox")
    if Path(name).suffix.lower() not in MIMES:
        raise ValueError("Supported sources: PDF, PNG and JPEG")
    return name


def validate_source(name,data):
    mime=MIMES[Path(source_name(name)).suffix.lower()]
    if not data or len(data)>MAX_BYTES:
        raise ValueError("File limit: 20 MiB")
    if not ((mime=="application/pdf" and data.startswith(b"%PDF-")) or
            (mime=="image/png" and data.startswith(b"\x89PNG\r\n\x1a\n")) or
            (mime=="image/jpeg" and data.startswith(b"\xff\xd8"))):
        raise ValueError("File signature does not match its extension")
    return mime


def inbox(root):
    p=Path(root)/"inbox"
    p.mkdir(parents=True,exist_ok=True)
    if p.is_symlink():raise ValueError("Inbox must not be a symlink")
    return p


def read_source(root,name):
    path=inbox(root)/source_name(name)
    try:
        # No symlink following or blocking on a device/FIFO.
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError as exc:
        raise KeyError(name) from exc
    except OSError as exc:
        raise ValueError("Cannot open a regular inbox file") from exc
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
            raise ValueError("Inbox source must be a regular file, 1 byte–20 MiB")
        data=stream.read(MAX_BYTES+1)
    mime=validate_source(name,data)
    return data,mime,hashlib.sha256(data).hexdigest()


def stage(root,name,data):
    name=source_name(name);mime=validate_source(name,data)
    folder=inbox(root)
    # Publish only complete bytes; never overwrite an existing source.
    fd,tmp=tempfile.mkstemp(prefix=".incoming-",dir=folder)
    try:
        with os.fdopen(fd,"wb") as stream:stream.write(data)
        try:os.link(tmp,folder/name)
        except FileExistsError as exc:raise ValueError("A file with this name already exists in the inbox") from exc
    finally:Path(tmp).unlink(missing_ok=True)
    return {"name":name,"mime":mime,"sha256":hashlib.sha256(data).hexdigest(),"size":len(data)}


def versions(documents,digest):
    return [{k:d[k] for k in ("id","strategy","status","filename")} for d in documents if d["sha256"]==digest]


def list_sources(root,documents,offset=0,limit=20):
    if not 0<=offset<=10000 or not 1<=limit<=20:raise ValueError("Invalid inbox page")
    files=sorted(p.name for p in inbox(root).iterdir() if not p.name.startswith(".") and p.suffix.lower() in MIMES)
    out=[]
    for name in files[offset:offset+limit]:
        try:
            data,mime,digest=read_source(root,name)
            out.append({"name":name,"mime":mime,"size":len(data),"sha256":digest,"versions":versions(documents,digest)})
        except (ValueError,KeyError) as exc:
            out.append({"name":name,"error":str(exc),"versions":[]})
    return {"results":out,"total":len(files),"offset":offset,"next_offset":offset+limit if offset+limit<len(files) else None}


def inspect_source(root,name,documents):
    data,mime,digest=read_source(root,name)
    facts={"name":name,"mime":mime,"size":len(data),"sha256":digest,"versions":versions(documents,digest),
           "methods":methods(mime)}
    if mime=="application/pdf":
        import pymupdf
        try:
            with pymupdf.open(stream=data,filetype="pdf") as pdf:
                if pdf.is_encrypted or not 1<=len(pdf)<=60:
                    raise ValueError("PDF must have 1–60 unencrypted pages")
                facts["pages"]=len(pdf)
                # Sample the beginning, middle and end. Counts are observations,
                # not a classification or a recommendation.
                sample=sorted({0,len(pdf)//2,len(pdf)-1})
                facts["sample_pages"]=[]
                for i in sample:
                    page=pdf[i];text=page.get_text("text").strip()
                    facts["sample_pages"].append({"page":i+1,"text_characters":len(text),
                        "image_placements":len(page.get_image_info()),"vector_paths":len(page.get_cdrawings()),
                        "width_pt":round(page.rect.width,2),"height_pt":round(page.rect.height,2),
                        "text_excerpt":text[:350]})
        except (RuntimeError,ValueError) as exc:
            raise ValueError("Cannot inspect PDF: "+str(exc)[:180]) from exc
    else:
        from PIL import Image
        try:
            with Image.open(io.BytesIO(data)) as img:
                if img.width*img.height>40_000_000:raise ValueError("Image exceeds 40 megapixels")
                facts["pages"]=1;facts["width"]=img.width;facts["height"]=img.height
        except (OSError,Image.DecompressionBombError) as exc:
            raise ValueError("Cannot inspect source image") from exc
    return facts


def preview_source(root,name,digest,page_number=1):
    """Return bounded real pixels for a current inbox file, not a model guess."""
    data,mime,actual=read_source(root,name)
    if actual!=digest:raise ValueError("Inbox source changed; inspect it again")
    if not 1<=page_number<=60:raise ValueError("Invalid source page")
    try:
        if mime=="application/pdf":
            import pymupdf
            with pymupdf.open(stream=data,filetype="pdf") as pdf:
                if pdf.is_encrypted or not 1<=len(pdf)<=60 or page_number>len(pdf):
                    raise ValueError("Invalid source page")
                page=pdf[page_number-1]
                scale=min(2,1200/max(page.rect.width,page.rect.height))
                return page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False).tobytes("png")
        from PIL import Image,ImageOps
        if page_number!=1:raise ValueError("Image has one page")
        with Image.open(io.BytesIO(data)) as img:
            if img.width*img.height>40_000_000:raise ValueError("Image exceeds 40 megapixels")
            preview=ImageOps.exif_transpose(img).convert("RGB")
            preview.thumbnail((1200,1200));out=io.BytesIO();preview.save(out,format="PNG")
            return out.getvalue()
    except (RuntimeError,OSError) as exc:
        raise ValueError("Cannot render source page") from exc


def export_path(root,ident):
    if not ID.fullmatch(ident):raise ValueError("Invalid document ID")
    return Path(root)/"processed"/ident/"document.md"


def export_document(root,evidence_root,store,ident):
    """Publish a portable Markdown bundle from persisted evidence, without an LLM."""
    doc=store.document(ident)
    if doc["status"]!="ready":raise ValueError("Processing must finish before export")
    rows=store.document_evidence(ident,reading_order=True)
    target=export_path(root,ident);parent=target.parent.parent
    parent.mkdir(parents=True,exist_ok=True)
    if parent.is_symlink() or target.parent.is_symlink():raise ValueError("Invalid export directory")
    if target.is_file() and not target.is_symlink():
        existing=(doc.get("processing") or {}).get("markdown_export") or {}
        size=sum(p.stat().st_size for p in target.parent.rglob("*") if p.is_file() and not p.is_symlink())
        return {**{k:existing[k] for k in ("export_seconds",) if k in existing},
                "status":"ready","path":f"processed/{ident}/document.md","bundle_bytes":size}
    if target.parent.exists():raise ValueError("Export directory already exists without a complete Markdown bundle")
    started=time.perf_counter()
    tmp=Path(tempfile.mkdtemp(prefix=".export-",dir=parent))
    try:
        # Document filenames and provider output are data, never filesystem paths.
        title=html.escape(doc["filename"].replace("\n"," "))
        lines=[f"# {title}","",f"- Method: {doc['strategy']}",f"- SHA-256: `{doc['sha256']}`",
               f"- Extraction quality: {(doc.get('processing') or {}).get('quality','unknown')}",""]
        current=None;copied=set()
        def copy_asset(rel):
            if not rel:return None
            src=(Path(evidence_root)/rel).resolve()
            base=(Path(evidence_root)/ident).resolve()
            if not src.is_relative_to(base) or not src.is_file():raise ValueError("Invalid source image")
            dest=src.relative_to(base)
            if dest.parts[0] not in ("pages","crops"):raise ValueError("Invalid source image")
            if dest not in copied:
                (tmp/dest).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,tmp/dest);copied.add(dest)
            return dest.as_posix()
        for e in rows:
            if current!=e["page_num"]:
                current=e["page_num"]
                lines+=["",f"## Page {current}" if current is not None else "## Extracted text",""]
                page=copy_asset(e["page_image_path"])
                if page:lines += [f"[Original page image]({page})",""]
            if e["element_type"]=="page_image":continue
            lines += [f"<!-- evidence: {e['id']} | type: {e['element_type']} | bbox: {e['bbox']} -->",""]
            content=e["table_markdown"] or e["raw_text"]
            if content:lines += [content,""]
            crop=copy_asset(e["crop_image_path"])
            if crop:lines += [f"![Source region]({crop})",""]
            if e["summary"]:lines += ["**Model-generated visual description**","",e["summary"],""]
        if not any(e["element_type"]!="page_image" for e in rows):
            lines+=["Original page pixels only; no text or table extraction was requested.",""]
        (tmp/"document.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
        size=sum(p.stat().st_size for p in tmp.rglob("*") if p.is_file())
        try:tmp.rename(target.parent)
        except OSError:
            if not target.is_file() or target.is_symlink():raise
        return {"status":"ready","path":f"processed/{ident}/document.md","bundle_bytes":size,
                "export_seconds":round(time.perf_counter()-started,4)}
    finally:
        if tmp.exists():shutil.rmtree(tmp)
