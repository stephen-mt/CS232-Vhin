"""Whole-PDF media representation ablation on a frozen external subset.

Uses actual Vhin extraction, ContextStore indexes and search. Questions/answers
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
from vhin.context import ContextStore, KnowledgeDraft, Scope, dump, now
from vhin.provider import embed, embedding_model, model_config

REGIONS = json.loads((ROOT / "multimedia_regions.json").read_text())
MANIFEST = json.loads((ROOT / "multimedia_manifest.json").read_text())
SCOPE = Scope(domains=["multimedia"], datasets=[])
MODES = {"A": (False, False), "B": (True, False), "C": (False, True), "D": (True, True)}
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


def extract(directory, work):
    """Run identical ingestion worker, isolated per document. Retain failures."""
    (work / "uploads").mkdir(parents=True, exist_ok=True)
    (work / "evidence").mkdir(exist_ok=True)
    (work / "extraction").mkdir(exist_ok=True)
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
                            json.dumps({"id": ident, "mime": "application/pdf"}), str(output)],
                           env=env, timeout=int(os.getenv("VHIN_INGEST_TIMEOUT","1200")), check=True)
            result = json.loads(output.read_text())
            result["elapsed_seconds"] = round(time.monotonic() - start, 2)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            result = {"pages": d["pages"], "evidence": [], "error": type(exc).__name__}
        result["source_sha256"] = d["sha256"]
        result["vision_model"] = os.getenv("GEMINI_VISION_MODEL") if model_config()["vision"] else None
        output.write_text(json.dumps(result, ensure_ascii=False))
    return read_extraction(work)


def read_extraction(work):
    from PIL import Image, ImageChops
    from vhin.ingest_v2 import crop_bounds
    docs = []
    for i, d in enumerate(MANIFEST["documents"], 1):
        ident = f"doc-{i}"
        r = json.loads((work / "extraction" / (ident + ".json")).read_text())
        if r.get("source_sha256") != d["sha256"] or r["pages"] != d["pages"]:
            raise ValueError("Extraction provenance mismatch: " + ident)
        entries = []
        geometry = crops = crop_valid = 0
        for j, ev in enumerate(r["evidence"]):
            box = ev["bbox"]
            page = work / "evidence" / ev["page_image_path"]
            with Image.open(page) as im:
                valid = (im.size == (ev["page_width"], ev["page_height"])
                         and page.name == f"page_{ev['page_num']}.png"
                         and 1 <= ev["page_num"] <= d["pages"]
                         and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1)
                geometry += int(valid)
                if ev.get("crop_image_path"):
                    crops += 1
                    with Image.open(work / "evidence" / ev["crop_image_path"]) as crop:
                        expected = im.crop(crop_bounds(box, *im.size))
                        crop_valid += int(valid and crop.size == expected.size and ImageChops.difference(crop.convert("RGB"), expected.convert("RGB")).getbbox() is None)
            entries.append(ev | {"stable_id": f"{ident}-{j:05d}"})
        kinds = collections.Counter(e["element_type"] for e in entries)
        coverage = {"document": d["filename"], "pages": d["pages"], "evidence_items": len(entries),
                    "pages_with_evidence": len({e["page_num"] for e in entries}), "kinds": dict(kinds),
                    "geometry_valid": geometry, "crops": crops, "crop_pixel_match": crop_valid,
                    "tables_with_structure": sum(bool(e.get("table_markdown")) for e in entries),
                    "vision_enriched": sum(bool(e.get("summary")) for e in entries),
                    "processing": r.get("processing"), "error": r.get("error"),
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
                     probe["element_type"] == "text" and e["element_type"] not in {"table", "picture"})]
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


def populate(store, docs, condition):
    tables, vision = MODES[condition]
    store.domain("multimedia", "External PDF ablation", "Whole PDF evidence; no benchmark labels")
    by_id = {}
    with store.connect(True) as db:
        for d, ident, entries, _ in docs:
            db.execute("INSERT INTO documents(id,filename,sha256,mime,domain_id,status,created_at,updated_at) VALUES(?,?,?,?,?,'ready',?,?)",
                       (ident, d["filename"], d["sha256"], "application/pdf", "multimedia", now(), now()))
            for e in entries:
                eid = e["stable_id"]
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (eid, ident, e["page_num"], e["element_type"], dump(e["bbox"]), e["page_width"], e["page_height"],
                            e["page_image_path"], e.get("crop_image_path"), e["raw_text"],
                            e.get("table_html") if tables else None, e.get("table_markdown") if tables else None,
                            e.get("summary") if vision else None, int(vision and bool(e.get("summary")))))
                # Use the same title/body construction as ingestion. Keep even
                # empty pictures as metadata-only candidates in EVERY condition.
                body = e["raw_text"].strip() or f'Extracted {e["element_type"]} on page {e["page_num"]}.'
                draft = KnowledgeDraft(domain_id="multimedia", title=f'{d["filename"]} · p.{e["page_num"]} · {e["element_type"]}'[:200],
                    concept_key="evidence-" + eid, body=body, kind="snippet", source_kind="extracted",
                    source_ref=d["filename"], source_version=d["sha256"], evidence_ids=[eid])
                store._create(db, draft, eid)
                db.execute("INSERT INTO snippet_sources VALUES(?,?,?,?,?,?)", (eid, "document:" + d["filename"], d["sha256"], 1, "", now()))
                by_id[eid] = {"document": d["filename"], "page": e["page_num"], "kind": e["element_type"], "bbox": e["bbox"]}
    return by_id


def index(store, model, cache):
    for ident, body, digest in store.embedding_texts("media", model, 10000):
        if digest not in cache:
            cache[digest] = embed(body)
        if not store.save_embedding(ident, "media", model, digest, cache[digest]):
            raise RuntimeError("Embedding write failed")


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


def evaluate(docs, questions, dense=True):
    model = embedding_model() if dense else None
    if dense and not model:
        raise RuntimeError("Dense mode requires a configured embedding provider; use --lexical explicitly otherwise")
    visual_count = sum(c["vision_enriched"] for _, _, _, c in docs)
    records, summaries, status = [], {}, {}
    has_evidence = any(entries for _, _, entries, _ in docs)
    query_vectors = {q["question_id"]: embed(q["question"], query=True) for q in questions} if model and has_evidence else {}
    cache = {}
    for condition in (*MODES, "D_ontorank"):
        if not has_evidence:
            status[condition] = {"status": "not_run", "reason": "All document extractions failed"}
            summaries[condition] = None
            continue
        if condition in {"C", "D", "D_ontorank"} and not visual_count:
            status[condition] = {"status": "not_run", "reason": "No real vision summaries available"}
            summaries[condition] = None
            continue
        with tempfile.TemporaryDirectory(prefix="vhin-mm-index-") as tmp:
            store = ContextStore(Path(tmp) / "ontology.db")
            candidates = populate(store, docs, "D" if condition == "D_ontorank" else condition)
            if not candidates:
                raise RuntimeError("No extracted evidence in any document")
            if model:
                index(store, model, cache)
            rows = []
            for q in questions:
                start = time.perf_counter()
                result = store.search(q["question"], SCOPE,
                    "multimodal_ontorank" if condition == "D_ontorank" else "multimodal_hybrid",
                    5, query_vectors.get(q["question_id"]), model)
                elapsed = (time.perf_counter() - start) * 1000
                if dense and result.get("vector_unavailable"):
                    raise RuntimeError("Dense mode unexpectedly fell back")
                ranked = [candidates[r["id"]] | {"id": r["id"]} for r in result["results"]]
                rows.append(q | {"condition": condition, "ranked": ranked, "effective_mode": result["effective_mode"],
                                 "latency_ms": round(elapsed, 2), **score_pages(ranked, q)})
            records.extend(rows)
            summaries[condition] = aggregate(rows) | {
                "by_modality": {m: aggregate([r for r in rows if m in r["modalities"]]) for m in LABELS.values()},
                "multi_page": aggregate([r for r in rows if len(r["pages"]) > 1])}
            status[condition] = {"status": "measured", "candidate_count": len(candidates),
                                 "effective_modes": sorted({r["effective_mode"] for r in rows})}
            print(condition, summaries[condition]["page_recall_at_5"], flush=True)
    return {"schema_version": 1, "manifest": MANIFEST, "embedding_model": model,
            "vision_model": ", ".join(sorted({c["vision_model"] for _, _, _, c in docs if c["vision_enriched"] and c.get("vision_model")})) or None,
            "extraction": [c for _, _, _, c in docs], "regions": region_diagnostics(docs), "status": status, "summary": summaries, "records": records,
            "limitations": ["Upstream page labels, not region-level gold boxes or answer accuracy. Six hand-reviewed reference regions are a separate diagnostic. Crop checks verify geometric/pixel integrity.",
                            "Modality groups overlap. All questions retained, including failed-document and multi-page cases.",
                            "No artificial certified relations, authority, feedback or query mappings were generated. D_ontorank is a limited comparison on ungoverned PDF snippets.",
                            "Same full corpus and metadata-only picture candidates across conditions; production may omit empty unenriched pictures.",
                            "Query-vector latency and ingestion are not included in measured search latency."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--download-only", action="store_true", help="Fetch and verify public inputs, then exit")
    parser.add_argument("--no-vision", action="store_true", help="Disable external vision calls for this run")
    parser.add_argument("--reuse-extraction", action="store_true")
    parser.add_argument("--lexical", action="store_true")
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
    if args.no_vision:
        os.environ.pop("GEMINI_VISION_MODEL", None)
    work = args.work_dir.resolve()
    docs = read_extraction(work) if args.reuse_extraction else extract(directory, work)
    result = evaluate(docs, questions, dense=not args.lexical)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
