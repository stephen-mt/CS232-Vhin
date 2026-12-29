# Setup & usage

## Run

Follow the [quick start](../README.md). The workspace listens on loopback port 8000.

```sh
docker compose ps
docker compose logs -f api ingest-worker
docker compose up -d --build --remove-orphans
```

Keep named volumes on upgrades; do not use `docker compose down -v` unless you intend to delete local data. Existing v3 data is retained; legacy v2 data is not migrated.

### Models

Configure only the features you use in `.env`.

| Feature | Variables |
|---|---|
| Data Agent / schema extraction | `GEMINI_API_KEY`, `GEMINI_MODEL` |
| Vision enrichment | `GEMINI_API_KEY`, `GEMINI_VISION_MODEL` |
| Local dense retrieval | `EMBEDDING_PROVIDER=local_cpu`, `LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5` |
| Gemini dense retrieval | `EMBEDDING_PROVIDER=gemini`, `GEMINI_EMBEDDING_MODEL` |

BM25, local document processing and SQL do not require an API key. Use model IDs permitted by your provider. Recreate containers after changing configuration:

```sh
docker compose up -d --force-recreate api ingest-worker
```

Native visual retrieval uses the optional CPU image:

```sh
docker compose -f compose.yaml -f compose.visual.yaml up -d --build
```

Set a compatible `VHIN_VISUAL_MODEL` and revision if needed. First-time model downloads can take time. For offline Docling processing, set `VHIN_DOCLING_MODELS` to accessible checkpoints.

## Documents

Upload PDF, PNG or JPEG files (20 MiB, up to 60 PDF pages), or stage them in the volume inbox:

```sh
python3 scripts/generate_demo_pdf.py data/retail-policy.pdf --visual
docker compose cp data/retail-policy.pdf api:/data/volume/inbox/
```

| Processing method | Use |
|---|---|
| PDF text layer | Digital PDF with embedded text; no OCR or table reconstruction |
| Docling layout | Document layout, reading order, tables and optional OCR |
| Docling full-page OCR | Scans, photos and weak text layers |
| Docling + vision | Layout and Gemini visual descriptions / chart data |
| Original page pixels | Raster-only evidence for native visual search |

In **Documents → Volume inbox**, inspect files and queue a method. **Process with agent** opens a draft instruction; review it and send. Sending images to the model requires separate permission. Processing is asynchronous; the library shows progress, failures, and retry controls. Restart the ingestion worker if it is offline.

Successful jobs export portable Markdown bundles to `/data/volume/processed/<document-id>/`. Copy them out when needed:

```sh
docker compose cp api:/data/volume/processed ./data/exports
```

## Search and analysis

1. Open Search, select documents, a representation and ranker. Build the index first for dense, RRF or native visual retrieval.
2. Inspect returned source pages and crops.
3. Open Data Agent, select the desired retrieval scope, and ask a question. The activity timeline shows tools and SQL. Use Ontology to inspect schemas and add linked context.

## Document-to-table demo

Generate three synthetic invoices in the inbox:

```sh
docker compose exec -T api python - /data/volume/inbox < scripts/generate_invoice_demo.py
```

Process with PDF text layer. In **Documents → Extract data**, select the three ready documents and define dataset `invoices`:

| Field | Type | Description |
|---|---|---|
| invoice_id | Text | Invoice identifier |
| total | Decimal | Invoice total, without currency |
| due_date | Date | Payment due date |

Run extraction; inspect values and their source quotes. The third invoice deliberately lacks a total. Publish accepted records; find the tables in Ontology and ask Data Agent to sum their amounts with citations.

Extraction supports one record per document, up to 20 documents and 20 fields per run. Dates must be ISO or unambiguous written English; decimal numbers use a decimal point and optional comma thousands separator. Oversized evidence context (100,000 serialized source characters) is rejected. Published datasets are limited to 32 per workspace. Visual transcriptions must be explicitly enabled and verified against pixels.

## Custom structured data

The default warehouse includes a synthetic commerce snapshot. Import local CSV or Parquet into a new snapshot:

```sh
uv run --locked python scripts/import_snapshot.py data/snapshot orders=data/orders.csv
docker compose -f compose.yaml -f compose.snapshot.yaml up -d --build
```
 Inspect `/api/manifest` and bind semantic definitions to the exact snapshot ID. Custom directories can be set using `VHIN_ONTOLOGY_DIR` and `VHIN_METRICS_DIR` (mount read-only in the API).

## Development

Python 3.12, uv and Node 22 are required.

```sh
uv sync --locked --extra ingest --extra local-embedding
uv run python scripts/seed_demo.py /tmp/vhin-snapshot
export PYTHONPATH=backend
export VHIN_SNAPSHOT_DIR=/tmp/vhin-snapshot
export VHIN_WAREHOUSE_URL=http://127.0.0.1:8012
# Run in separate terminals:
uv run uvicorn vhin.warehouse:app --port 8012
uv run python -m vhin.ingest_v2
uv run uvicorn vhin.api_v2:app --port 8000
# Frontend:
cd frontend && npm ci && npm run dev
```

Local state defaults to `/tmp/vhin-v3`. Keep the API and worker database, upload, evidence, volume and publication paths consistent. Run the warehouse and API with the same publication directory. Do not run multiple ingestion workers on one database.
