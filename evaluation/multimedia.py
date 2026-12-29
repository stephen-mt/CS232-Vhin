"""Whole-PDF media representation ablation on a frozen external subset.

Uses actual Vhin extraction, DocumentStore indexes and search. Questions/answers
never enter the corpus. No production ranking parameters are changed.
"""
from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
from vhin.documents import DocumentStore
from vhin.retrieval import index as build_index, search
from vhin.provider import embed, embedding_model, model_config

REGIONS = json.loads((ROOT / "multimedia_regions.json").read_text())
MANIFEST = json.loads((ROOT / "multimedia_manifest.json").read_text())
MODES = {"text": "text", "structure": "structure", "vision": "vision"}
LABELS = {"Pure-text (Plain-text)": "text", "Generalized-text (Layout)": "layout",
          "Table": "table", "Chart": "chart", "Figure": "figure"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(directory):
    base = MANIFEST["source_repo"].replace("https://github.com/", "https://raw.githubusercontent.com/") + "/" + MANIFEST["source_commit"] + "/data/"
    (directory / "pdfs").mkdir(parents=True, exist_ok=True)
    for name, target, digest in [
        ("samples.json", directory / "samples.json", MANIFEST["samples_sha256"]),
        *[("documents/" + quote(d["filename"]), directory / "pdfs" / d["filename"], d["sha256"]) for d in MANIFEST["documents"]],
    ]:
        if target.exists() and sha(target) == digest:
            continue
        with urlopen(base + name, timeout=120) as response:
            data = response.read(21 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Downloaded upstream file hash mismatch")
        target.write_bytes(data)


def load_input(directory):
    if sha(directory / "samples.json") != MANIFEST["samples_sha256"]:
        raise ValueError("Upstream annotations hash mismatch")
    records = json.loads((directory / "samples.json").read_text())
    docs = {d["filename"]: d for d in MANIFEST["documents"]}
    for d in docs.values():
        if sha(directory / "pdfs" / d["filename"]) != d["sha256"]:
            raise ValueError("PDF hash mismatch: " + d["filename"])
    selected = []
    for i in MANIFEST["question_indices"]:
        q = records[i]
        pages = sorted(set(ast.literal_eval(q["evidence_pages"])))
        if q["doc_id"] not in docs or not pages or not all(1 <= n <= docs[q["doc_id"]]["pages"] for n in pages):
            raise ValueError("Invalid frozen question or page")
        selected.append({"question_id": str(i), "question": q["question"], "document": q["doc_id"],
                         "pages": pages, "modalities": [LABELS[m] for m in ast.literal_eval(q["evidence_sources"])]})
    if len(selected) != MANIFEST["question_count"]:
        raise ValueError("Frozen question count mismatch")
    return selected


def extract(directory, work, processing=None):
    """Run identical ingestion worker, isolated per document. Retain failures."""
    (work / "uploads").mkdir(parents=True, exist_ok=True)
    (work / "evidence").mkdir(exist_ok=True)
    (work / "extraction").mkdir(exist_ok=True)
    strategy=processing or ("vision" if model_config()["vision"] else "layout")
    if strategy=="vision" and not model_config()["vision"]:
        raise ValueError("Vision extraction requested but Gemini vision is not configured")
    env = os.environ | {"VHIN_UPLOADS": str(work / "uploads"), "VHIN_EVIDENCE": str(work / "evidence"),
                        "PYTHONPATH": str(ROOT.parent / "backend"), "VHIN_OCR": "on"}
    for i, d in enumerate(MANIFEST["documents"], 1):
        ident = f"doc-{i}"
        output = work / "extraction" / (ident + ".json")
        if output.exists():
            raise ValueError("Extraction output already exists; use a new work directory or --reuse-extraction explicitly")
        shutil.copyfile(directory / "pdfs" / d["filename"], work / "uploads" / ident)
        print("Extracting", ident, d["filename"], flush=True)
        start = time.monotonic()
        try:
            subprocess.run([sys.executable, "-m", "vhin.ingest_v2", "extract",
                            json.dumps({"id": ident, "mime": "application/pdf", "strategy": strategy}), str(output)],
                           env=env, timeout=int(os.getenv("VHIN_INGEST_TIMEOUT","1200")), check=True)
            result = json.loads(output.read_text())
            result["elapsed_seconds"] = round(time.monotonic() - start, 2)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            result = {"pages": d["pages"], "evidence": [], "error": type(exc).__name__}
        result["source_sha256"] = d["sha256"]
        result["vision_model"] = os.getenv("GEMINI_VISION_MODEL") if strategy=="vision" else None
        result["requested_processing"] = strategy
        output.write_text(json.dumps(result, ensure_ascii=False))
    return read_extraction(work)


def read_extraction(work, *, verify_pixels=True):
    from PIL import Image, ImageChops
    from vhin.ingest_v2 import crop_bounds
    docs = []
    for i, d in enumerate(MANIFEST["documents"], 1):
        ident = f"doc-{i}"
        source = work / "extraction" / (ident + ".json")
        r = json.loads(source.read_text())
        if r.get("source_sha256") != d["sha256"] or r["pages"] != d["pages"]:
            raise ValueError("Extraction provenance mismatch: " + ident)
        entries = []
        geometry = crops = crop_valid = 0
        for j, ev in enumerate(r["evidence"]):
            box = ev["bbox"]
            expected_page = f"{ident}/pages/page_{ev['page_num']}.png"
            expected_crop = f"{ident}/crops/{ev['id']}.png"
            if ev["page_image_path"] != expected_page or (ev.get("crop_image_path") and ev["crop_image_path"] != expected_crop) or "/" in ev["id"] or "\\" in ev["id"]:
                raise ValueError("Unexpected evidence asset path")
            valid = (ev["page_width"] > 0 and ev["page_height"] > 0 and
                     1 <= ev["page_num"] <= d["pages"] and len(box)==4 and
                     0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1)
            crops += int(bool(ev.get("crop_image_path")))
            if verify_pixels:
                page = work / "evidence" / expected_page
                with Image.open(page) as im:
                    valid = valid and im.size == (ev["page_width"], ev["page_height"])
                    if ev.get("crop_image_path"):
                        with Image.open(work / "evidence" / expected_crop) as crop:
                            expected = im.crop(crop_bounds(box, *im.size))
                            crop_valid += int(valid and crop.size == expected.size and ImageChops.difference(crop.convert("RGB"), expected.convert("RGB")).getbbox() is None)
            geometry += int(valid)
            entries.append(ev | {"stable_id": f"{ident}-{j:05d}"})
        kinds = collections.Counter(e["element_type"] for e in entries)
        coverage = {"document": d["filename"], "pages": d["pages"], "evidence_items": len(entries),
                    "pages_with_evidence": len({e["page_num"] for e in entries}), "kinds": dict(kinds),
                    "geometry_valid": geometry, "crops": crops, "crop_pixel_match": crop_valid if verify_pixels else None,
                    "provenance_verification": "pixels" if verify_pixels else "metadata_only", "extraction_sha256": sha(source),
                    "tables_with_structure": sum(bool(e.get("table_markdown")) for e in entries),
                    "vision_enriched": sum(bool(e.get("summary")) for e in entries),
                    "processing": r.get("processing"), "requested_processing": r.get("requested_processing"), "error": r.get("error"),
                    "elapsed_seconds": r.get("elapsed_seconds"), "vision_model": r.get("vision_model")}
        docs.append((d, ident, entries, coverage))
    return docs


def region_diagnostics(docs):
    """Hand-reviewed source regions; no probes or labels enter retrieval."""
    def iou(a, b):
        inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
        area = lambda x: (x[2] - x[0]) * (x[3] - x[1])
        return inter / (area(a) + area(b) - inter) if inter else 0.0

    def norm(text):
        return " ".join(re.findall(r"[\w%]+", text.casefold()))

    result = []
    for probe in REGIONS["probes"]:
        entries = next(e for d, _, e, _ in docs if d["filename"] == probe["document"])
        possible = [e for e in entries if e["page_num"] == probe["page"] and
                    (e["element_type"] == probe["element_type"] or
                     probe["element_type"] == "text" and e["element_type"] not in {"table", "picture", "page_image"})]
        best = max(possible, key=lambda e: iou(e["bbox"], probe["bbox"]), default=None)
        overlap = iou(best["bbox"], probe["bbox"]) if best else 0
        # A distant element on the page is not a correct region.
        matched = best if overlap >= .5 else None
        raw = (matched or {}).get("raw_text") or ""
        table = (matched or {}).get("table_markdown") or ""
        vision = (matched or {}).get("summary") or ""
        def labels(text):
            if not probe["labels"]:
                return None
            tokens = " " + norm(text) + " "
            return sum((" " + norm(label) + " ") in tokens for label in probe["labels"])
        row_hits = sum(any(all((" " + norm(cell) + " ") in (" " + norm(line) + " ") for cell in cells)
                           for line in table.splitlines()) for cells in probe["table_rows"])
        result.append(probe | {"best_iou": round(overlap, 4), "region_match_at_50": bool(matched),
                               "matched_kind": best["element_type"] if best else None,
                               "matched_bbox": best["bbox"] if best else None,
                               "labels_raw": labels(raw), "labels_table": labels(raw+" "+table),
                               "labels_vision": labels(raw+" "+vision) if vision else None,
                               "structured_rows_matched": row_hits if probe["table_rows"] else None})
    return result


def populate(store, docs):
    """One corpus, identical source elements for all representation comparisons."""
    start=time.perf_counter()
    for d, ident, entries, coverage in docs:
        if not entries:continue
        strategy=(coverage.get("processing") or {}).get("strategy") or coverage.get("requested_processing") or ("vision" if coverage.get("vision_enriched") else "layout")
        store.register(ident,d["filename"],d["sha256"],"application/pdf",strategy)
        store.complete(ident,{"pages":d["pages"],"evidence":entries,"processing":coverage.get("processing") or {}})
    return round(time.perf_counter()-start,4)


def ranked_pages(result):
    return [{"id":r["id"],"document":r["filename"],"page":r["page_num"],"kind":r["element_type"],"bbox":r["bbox"]} for r in result["results"]]


def score_pages(ranked, q):
    expected = {(q["document"], p) for p in q["pages"]}
    actual = [(r["document"], r["page"]) for r in ranked]
    hit = expected.intersection(actual)
    return {"page_recall_at_5": len(hit) / len(expected),
            "all_pages_at_5": int(hit == expected), "page_hit_at_1": int(bool(actual) and actual[0] in expected),
            "page_mrr_at_5": next((1 / (i + 1) for i, key in enumerate(actual) if key in expected), 0),
            "missing_pages": sorted(p for _, p in expected - hit)}


def aggregate(rows):
    if not rows:
        return None
    fields = ("page_recall_at_5", "all_pages_at_5", "page_hit_at_1", "page_mrr_at_5")
    return {"count": len(rows), **{k: round(statistics.mean(r[k] for r in rows), 4) for k in fields},
            "p50_ms": round(statistics.median(r["latency_ms"] for r in rows), 2)}


def summarize(rows):
    return aggregate(rows) | {
        "by_modality": {m: aggregate([r for r in rows if m in r["modalities"]]) for m in LABELS.values()},
        "multi_page": aggregate([r for r in rows if len(r["pages"]) > 1])}


def evaluate(docs, questions, dense=True):
    """Hold extraction, questions, model, k and page setting fixed; compare
    representations and rankers as separate factors. Failures stay in the denominator."""
    model=embedding_model() if dense else None
    visual_count=sum(c.get("vision_enriched",0) for _,_,_,c in docs)
    text_layer_only=bool(docs) and all((c.get("processing") or {}).get("strategy",c.get("requested_processing"))=="pdf_text" for _,_,_,c in docs)
    has_evidence=any(e["element_type"]!="page_image" for _,_,entries,_ in docs for e in entries)
    summaries={};status={};records=[];costs={}
    with tempfile.TemporaryDirectory(prefix="vhin-mm-index-") as tmp:
        store=DocumentStore(Path(tmp)/"documents.db")
        lexical_seconds=populate(store,docs)
        query_vectors={}
        rankers=["bm25","dense","rrf"] if dense else ["bm25"]
        for strategy in MODES:
            if strategy=="structure" and text_layer_only:
                status[strategy]={"status":"not_run","reason":"PDF text-layer processing does not reconstruct table structure"}
                continue
            if not has_evidence or (strategy=="vision" and not visual_count):
                status[strategy]={"status":"not_run","reason":"No extracted evidence" if not has_evidence else "No genuine vision summaries"}
                continue
            if dense and model:
                try:costs[strategy]=build_index(store,strategy,model,embed)
                except Exception as exc:costs[strategy]={"status":"not_run","reason":type(exc).__name__}
            for ranker in rankers:
                for page_aware in (False,True):
                    key=f"{strategy}/{ranker}/"+("page" if page_aware else "element")
                    if ranker!="bm25" and (not model or costs.get(strategy,{}).get("status")=="not_run"):
                        status[key]={"status":"not_run","reason":"Requested text embeddings unavailable or indexing failed"}
                        continue
                    rows=[]
                    try:
                        for q in questions:
                            qv=None;encoding_ms=0
                            if ranker!="bm25":
                                if q["question_id"] not in query_vectors:
                                    started=time.perf_counter();vec=embed(q["question"],query=True)
                                    query_vectors[q["question_id"]]=(vec,(time.perf_counter()-started)*1000)
                                qv,encoding_ms=query_vectors[q["question_id"]]
                            started=time.perf_counter()
                            result=search(store,q["question"],strategy,ranker,5,page_aware=page_aware,query_vector=qv,model=model)
                            elapsed=(time.perf_counter()-started)*1000+encoding_ms
                            ranked=ranked_pages(result)
                            rows.append(q|{"condition":key,"ranked":ranked,"effective_mode":ranker,"latency_ms":round(elapsed,3),**score_pages(ranked,q)})
                    except Exception as exc:
                        status[key]={"status":"not_run","reason":type(exc).__name__,"completed_questions":len(rows)}
                        continue
                    if rows:
                        records.extend(rows);summaries[key]=summarize(rows)
                        status[key]={"status":"measured","candidate_count":result["candidate_count"],"vector_coverage":result["vector_coverage"]}
                        print(key,summaries[key]["page_recall_at_5"],flush=True)
        storage=store.storage()
        lexical_by_representation={strategy:{metric:sum((d["processing"] or {}).get("lexical_by_representation",{}).get(strategy,{}).get(metric,0) for d in store.list_documents()) for metric in ("seconds","content_bytes","entries")} for strategy in MODES}
    return {"schema_version":2,"benchmark":"MMLongBench-Doc","manifest":MANIFEST,"embedding_model":model,
            "extraction":[c for _,_,_,c in docs],"regions":region_diagnostics(docs),"status":status,"summary":summaries,"records":records,
            "indexing":{"lexical_seconds":lexical_seconds,"lexical_by_representation":lexical_by_representation,"embedding_by_representation":costs,"shared_storage":storage},
            "limitations":["Retrieval page recall, not answer accuracy or gold crop localization.",
                "Same extracted source elements; empty representations cannot match. Failed PDF extractions remain in the question denominator.",
                "Vision conditions use available real descriptions; inspect extraction coverage for partial runs.",
                "Query latency includes encoding; model initialization may occur on the first call. Shared SQLite footprint includes all lexical representations.",
                "No query labels in corpus; historical report files have a different ranking implementation."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--download-only", action="store_true", help="Fetch and verify public inputs, then exit")
    vision = parser.add_mutually_exclusive_group()
    vision.add_argument("--no-vision", action="store_true", help="Disable external vision calls for this run")
    vision.add_argument("--require-vision", action="store_true", help="Require real complete Gemini enrichment; otherwise report a failed condition")
    parser.add_argument("--processing", choices=["pdf_text","layout","ocr","vision"], help="Explicit ingestion method for a fresh extraction (default: configured layout/vision)")
    parser.add_argument("--reuse-extraction", action="store_true")
    parser.add_argument("--metadata-only", action="store_true", help="Rank cached extraction JSON without original raster assets; pixel verification is unavailable")
    parser.add_argument("--lexical", action="store_true")
    parser.add_argument("--native-visual", action="store_true", help="Also measure native page retrieval")
    parser.add_argument("--native-only", action="store_true", help="Native pages only; no OCR or external vision calls")
    args = parser.parse_args()
    directory = args.input_dir.resolve()
    if args.download or args.download_only:
        download(directory)
    questions = load_input(directory)
    if args.download_only:
        print("Verified", len(questions), "frozen questions and", len(MANIFEST["documents"]), "PDFs")
        return
    if not args.work_dir or not args.output:
        parser.error("--work-dir and --output are required for evaluation")
    if args.processing and (args.reuse_extraction or args.native_only):
        parser.error("--processing requires a fresh text/layout extraction")
    if args.no_vision and args.processing=="vision":
        parser.error("--no-vision cannot be combined with --processing vision")
    if args.require_vision and args.processing not in (None,"vision"):
        parser.error("--require-vision needs vision processing")
    if args.no_vision:
        os.environ.pop("GEMINI_VISION_MODEL", None)
    work = args.work_dir.resolve()
    if args.metadata_only and not args.reuse_extraction:
        parser.error("--metadata-only requires --reuse-extraction")
    if args.native_only and (args.reuse_extraction or args.metadata_only):
        parser.error("--native-only independently renders originals; use --native-visual --reuse-extraction for text + native independent comparison")
    if args.native_only:
        docs=[(d,f"doc-{i}",[],{"document":d["filename"],"pages":d["pages"],"evidence_items":0,
            "pages_with_evidence":0,"kinds":{},"geometry_valid":0,"crops":0,"crop_pixel_match":0,
            "tables_with_structure":0,"vision_enriched":0,"error":"OCR extraction not requested"})
            for i,d in enumerate(MANIFEST["documents"],1)]
        result=evaluate(docs,questions,dense=False)
        result["regions"]=[]
        for state in result["status"].values():state["reason"]="Native-only experiment; text extraction not requested"
    else:
        docs = read_extraction(work, verify_pixels=not args.metadata_only) if args.reuse_extraction else extract(directory, work,args.processing)
        result = evaluate(docs, questions, dense=not args.lexical)
    native_failed=False
    if args.native_visual or args.native_only:
        from native_visual import evaluate_native
        try:
            result["native_visual"]=evaluate_native(directory,work,docs,questions,dense=not args.lexical)
        except Exception as exc:
            native_failed=True
            print(f"Native visual experiment failed: {type(exc).__name__}: {str(exc)[:300]}",file=sys.stderr,flush=True)
            result["native_visual"]={"status":"not_run","reason":type(exc).__name__,"summary":{},"records":[],"checkpoint":os.getenv("VHIN_VISUAL_MODEL","ModernVBERT/colmodernvbert-hf")}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if args.require_vision and (not result.get("summary",{}).get("vision/bm25/element") or any(c.get("error") or (c.get("processing") or {}).get("vision_missing",0) for c in result["extraction"])):
        result["vision_requirement"]={"status":"not_run","reason":"Missing or incomplete genuine visual enrichment"}
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
        raise SystemExit(1)
    if native_failed or (not args.native_only and not result["summary"]) or any(v.get("status")=="not_run" for k,v in result["status"].items() if "/" in k and "/bm25/" not in k): raise SystemExit(1)


if __name__ == "__main__":
    main()
