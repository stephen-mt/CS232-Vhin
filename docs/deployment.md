# Deployment

Follow the README for Compose. The API serves the frontend at port 8000 on loopback; the ingestion worker shares document metadata with the API; the warehouse has no published port. They run as an unprivileged user. Only the worker modifies extracted assets; the API reads them.

Use new named volumes for v3. The v3-publications volume stores immutable extraction tables and provenance; it is read-only in the warehouse. Previous volumes are left untouched. When upgrading, docker compose up -d --build --remove-orphans removes obsolete containers but preserves named volumes. Existing v3 documents and sessions are retained; re-upload only when moving from legacy v2. No legacy ontology migration is provided. Do not run multiple ingestion workers on the same database.

For development without Docker (Python 3.12 and Node 22):

~~~sh
uv sync --locked --extra ingest --extra local-embedding
uv run python scripts/seed_demo.py /tmp/vhin-snapshot
export PYTHONPATH=backend
export VHIN_SNAPSHOT_DIR=/tmp/vhin-snapshot
export VHIN_WAREHOUSE_URL=http://127.0.0.1:8012
# In separate terminals with the same environment:
uv run uvicorn vhin.warehouse:app --port 8012
uv run python -m vhin.ingest_v2
uv run uvicorn vhin.api_v2:app --port 8000
# Build frontend (then restart API to serve it), or use Vite dev proxy:
cd frontend && npm ci && npm run build
~~~

Default local runtime paths are under /tmp/vhin-v3; override VHIN_DOCUMENT_DB, VHIN_SESSIONS_DB, VHIN_UPLOADS, VHIN_EVIDENCE, VHIN_PUBLICATIONS for persistent development. Docling may require an initial local model download. Set VHIN_DOCLING_MODELS to predownloaded artifacts for offline processing. A failed extraction is visible in Documents and can be retried without creating duplicate source records.

Benchmark or smoke tests should use isolated data/volumes. To validate a local stack, install httpx and run python scripts/smoke.py --document data/retail-policy.pdf --processing layout. Add --index only with an actual embedding model, and --chat only with actual Gemini configuration. To test raster-only ingestion, specify --processing raster. Unit tests use explicit fixtures for vector and model SDK contracts, not live-model accuracy.

Frontend control contracts: run npm test in frontend (Node 22). This is not a browser interaction test.

## Structured extraction

Configure both `GEMINI_API_KEY` and `GEMINI_MODEL` in the API and ingest-worker environment. Process sources before starting a run; a single worker resumes queued extraction after restart. Runs are limited to 20 documents, 20 fields and 100,000 serialized source characters per document. The current implementation supports one record per source (not invoice line-item expansion). Numeric parsing uses a decimal point and comma thousands separator; ambiguous numeric/date formats are rejected. Use ISO dates or written English month names. Publication requires at least one accepted record. Each run creates a separate table; it never overwrites an existing dataset. The local workspace supports up to 32 published datasets.

## Semantic definitions

The shipped demo definitions live in ontology/commerce.yaml and metrics/*.yaml. For a custom snapshot, inspect /api/manifest and author metadata with the exact snapshot_id (not demo_version). Dataset keys and metric column references must exist; invalid references are reported. Use VHIN_ONTOLOGY_DIR and VHIN_METRICS_DIR for custom directories (mount them read-only into the API container if using Compose). No additional database, worker or ranking index is required. The built-in definitions are illustrative; they do not automatically describe unrelated data. The Ontology view also supports user-authored knowledge linked to real assets and source evidence. It persists in the existing sessions volume; old snapshot entries become inactive and can be edited or removed without altering original documents.


## Document processing

Data teams select processing independently of the retrieval algorithm. The same original bytes may be processed by different methods; each method has its own document ID and evidence set. Duplicate bytes and method reuse the existing job.

| Method | Transformations | Workload and limits |
| --- | --- | --- |
| PDF text layer (`pdf_text`) | PyMuPDF native text blocks, coordinate transformation, original raster pages | Digital PDF with a usable text layer. No OCR, reconstructed tables or visual descriptions. Empty text layers fail explicitly. |
| Docling layout (`layout`) | Layout/reading order, optional configured OCR, table structure, Markdown/HTML, normalized geometry, actual crops and page images | Mixed text/table/figure PDF or image; local CPU. Existing `VHIN_OCR=off` disables OCR. |
| Docling full-page OCR (`ocr`) | Explicit RapidOCR full-page mode, Docling layout, table structure and crops | Scans, images and poor text layers. This explicit mode enables OCR even when default-layout OCR is disabled. Requires local model weights. |
| Docling + vision (`vision`) | Layout and tables plus Gemini descriptions of visual regions | Visual interpretation of crops; configured vision model and API quota required. Missing descriptions are recorded as partial. |
| Original page pixels (`raster`) | PyMuPDF or Pillow rasterization only | Native visual indexing/MaxSim; no OCR or text representation. |

### Volume workflow

The named Compose volume `v3-volume` is shared by API and the ingestion worker. Original files are placed in `/data/volume/inbox` without automatically starting extraction. Use Documents → Volume inbox → Stage file or copy files into the flat inbox:

```sh
docker compose cp ./data/retail-policy.pdf api:/data/volume/inbox/
```

Inspect source signatures, sampled embedded-text lengths, image placements, vector paths, dimensions and preview original pages. These are observations, not a heuristic router. Choose a method directly, or use **Process with agent**. This opens a new all-documents conversation with volume tools enabled and a draft instruction; review and send it. The agent can list, inspect, choose and queue jobs (up to five requests per turn), check status, or request export. Source excerpts may reach the configured chat model. Sending preview pixels or running Gemini crop enrichment in an agent conversation requires a separate opt-in. The agent never runs automatically just because a file appeared in the volume. Processing is asynchronous: check Documents or ask the agent again after completion.

For each successful extraction, the worker writes `processed/<document-id>/document.md` plus referenced page/crop PNGs. Markdown is assembled in evidence reading order from persisted text, structured table Markdown, visual descriptions and actual provenance; it is not a new LLM summary. Original filenames and evidence IDs, page numbers, normalized bounding boxes and SHA-256 remain traceable. Raster-only output contains page links with no invented text. Export failure is reported separately and can be retried from a ready document; prior documents can also be exported on demand. Portable bundles duplicate image bytes, so their size and export time are reported separately from extraction/indexing.

```sh
docker compose cp api:/data/volume/processed ./data/exports
```

The inbox is never removed by successful ingestion. Docker Compose down without `-v` preserves the inbox, output bundles and existing data.

When comparing extraction methods, select one version of each source in Search; selecting a different version of the same source replaces the selection. Indexing may still cover every version. A missing or modified Markdown bundle can be repaired from Documents; the old directory is backed up in the volume.
