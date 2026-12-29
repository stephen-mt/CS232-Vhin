# Deployment

Follow the README for Compose. The API serves the frontend at port 8000 on loopback; the ingestion worker shares document metadata with the API; the warehouse has no published port. They run as an unprivileged user. Only the worker modifies extracted assets; the API reads them.

Use new named volumes for v3. Previous volumes are left untouched. When upgrading, docker compose up -d --build --remove-orphans removes obsolete containers but preserves named volumes. Existing v3 documents and sessions are retained; re-upload only when moving from legacy v2. No legacy ontology migration is provided. Do not run multiple ingestion workers on the same database.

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

Default local runtime paths are under /tmp/vhin-v3; override VHIN_DOCUMENT_DB, VHIN_SESSIONS_DB, VHIN_UPLOADS, VHIN_EVIDENCE for persistent development. Docling may require an initial local model download. Set VHIN_DOCLING_MODELS to predownloaded artifacts for offline processing. A failed extraction is visible in Documents and can be retried without creating duplicate source records.

Benchmark or smoke tests should use isolated data/volumes. To validate a local stack, install httpx and run python scripts/smoke.py --document data/retail-policy.pdf --processing layout. Add --index only with an actual embedding model, and --chat only with actual Gemini configuration. To test raster-only ingestion, specify --processing raster. Unit tests use explicit fixtures for vector and model SDK contracts, not live-model accuracy.

Frontend control contracts: run npm test in frontend (Node 22). This is not a browser interaction test.

## Semantic definitions

The shipped demo definitions live in ontology/commerce.yaml and metrics/*.yaml. For a custom snapshot, inspect /api/manifest and author metadata with the exact snapshot_id (not demo_version). Dataset keys and metric column references must exist; invalid references are reported. Use VHIN_ONTOLOGY_DIR and VHIN_METRICS_DIR for custom directories (mount them read-only into the API container if using Compose). No additional database, worker or ranking index is required. The built-in definitions are illustrative; they do not automatically describe unrelated data. The Ontology view also supports user-authored knowledge linked to real assets and source evidence. It persists in the existing sessions volume; old snapshot entries become inactive and can be edited or removed without altering original documents.
