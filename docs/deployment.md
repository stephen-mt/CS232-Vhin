# Setup & usage

## Run

Follow the [quick start](../README.md). The workspace listens on loopback port 8000.

```sh
docker compose ps
docker compose logs -f api ingest-worker
docker compose up -d --build --remove-orphans
```

Keep named volumes on upgrades; do not use `docker compose down -v` unless you intend to delete local data. Existing v3 data is retained and migrated to per-source version tracking automatically. Legacy v2 data is not migrated. Stop the stack before upgrading an existing database; do not delete its volumes.

### Models

Configure only the features you use in `.env`.

| Feature | Variables |
|---|---|
| Data Agent / classification / schema extraction | `GEMINI_API_KEY`, `GEMINI_MODEL` |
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

In **Documents → Volume inbox**, inspect files and queue a method. **Process with agent** opens a draft instruction; review it and send. Sending images to the model requires separate permission. Processing is asynchronous; the library shows progress, failures, and retry controls. Open a source and choose Reprocess source to create another generation. Compare evidence and choose Make active when ready; old citations remain valid. Restart the ingestion worker if it is offline. A raster-only document has no text for classification or schema extraction; use OCR first or choose native visual retrieval.

Successful jobs export portable Markdown bundles to `/data/volume/processed/<document-id>/`. Copy them out when needed:

```sh
docker compose cp api:/data/volume/processed ./data/exports
```

## Search and analysis

1. Open Search, select documents, a representation and ranker. Check coverage and update missing index vectors first for dense, RRF or native visual retrieval.
2. Inspect returned source pages and crops.
3. Open Data Agent, select one or more document versions (or active documents), and ask a question. Explicit scope is fixed for an existing conversation; the default resolves active versions at each turn. The library can also open a document-scoped conversation directly. The activity timeline shows tools and SQL. Use Ontology to inspect schemas and add linked context.

## Document intelligence demo

Generate a mixed business inbox (synthetic invoices, scanned contract, claim and cover sheet):

```sh
docker compose exec -T api python - /data/volume/inbox --mixed < scripts/generate_invoice_demo.py
```

1. In **Documents → Volume inbox**, process digital PDFs with PDF text layer and the scanned agreement with Docling OCR. You can also ask the agent to inspect the inbox and choose methods.
2. In **Classify**, create taxonomy `business_documents` with types `invoice` (payment request), `contract` (signed business agreement), and `claim` (insurance reimbursement claim). Select the six ready documents, then run. Inspect the model's labels and supporting quotes; the cover sheet should be unknown. These are expected outcomes, not measured model results.
3. Select **Extract data** next to the invoice group and define dataset `invoices`:

| Field | Type | Description |
|---|---|---|
| invoice_id | Text | Invoice identifier |
| total | Decimal | Invoice total, without currency |
| due_date | Date | Payment due date |

4. Run extraction; inspect values, rejected records and their source quotes. The third invoice deliberately lacks a total. Include, exclude or correct records using the exact source and quote. Publish reviewed records, locate the tables in Ontology, then choose **Open Data Agent**. A new SQL workspace opens with a preview query; run it or switch to Conversation to ask questions.
5. Repeat for contract (`agreement_id`, `renewal_date`, `annual_fee`) or claim (`claim_id`, `policy_id`, `requested_reimbursement`). To classify another batch, reuse a selected taxonomy; reuse a selected extraction schema for additional documents. Exact version/model/configuration matches can skip repeat calls when enabled.

The worker handles up to 20 documents per run, 20 labels/fields, and eight 100,000-character evidence batches per document. Evidence regions are not split. Extraction publishes one record per document; line-item extraction is not supported. Visual transcriptions require explicit opt-in and pixel verification. Published datasets are immutable and limited to 32 per workspace. Dates and amounts use unambiguous formats; conflicting field values are rejected. Optional fields must be explicitly returned as null when missing. Older unpublished runs must be reviewed under the current validator; repeat extraction if current validation fails.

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

## Ontology branch

Check out `ontology` and rebuild the standard three services. In Ontology, open **Manage ontology**. Create a domain if needed, then a Page draft with Markdown content and/or source references. Publish and certify only after human review. Edit creates a new draft while the earlier published revision remains effective. Use **Assets & trust** to assign source assets to domains and certify/deprecate their current versions with a reason. The history remains available after a version changes. Deprecated assets and dependents are removed from automatic context; manual SQL is not access-controlled by these states. Related Pages are navigation, distinct from version-bound sources.

In **Learning sources**, choose an active evidence region, saved SQL receipt or catalog metadata asset and explicitly authorize Gemini. To learn automatically from active documents, recent saved SQL and catalog metadata, set `VHIN_ONTOLOGY_AUTO_LEARN=on` in `.env` and restart the API. This is an explicit data-transfer opt-in: source excerpts, SQL text, catalog metadata and labels are sent to the configured provider. SQL result rows and parameter values are not separately sent, but SQL/source text itself may contain sensitive literals. Keep automatic learning off if this is not authorized. Failed runs can be retried from the source panel. In **Snippets**, inspect the full source and explicitly approve each reusable observation before it enters context. Existing auto-activated snippets are migrated to pending once; duplicate legacy records are retained as superseded. Automatic learning pauses when 500 proposals await review.

Under **Context search**, compare BM25, authority-aware and hybrid ranking. Adjust each of the seven weights and the two relevance thresholds; freshness half-life is also configurable. Unsaved profiles apply to the current search only. **Save workspace profile** persists the settings used by the Data Agent and MCP. In auto mode the agent uses hybrid when its context index is complete; missing embeddings trigger a visible lexical-authority fallback. For explicit hybrid, configure an embedding model and build the context index; rebuild after Page or snippet changes. Rebuild the context embedding index (v3) after upgrading from earlier versions. Existing saved profiles retain usage weight 0 until changed. The default cosine threshold is a starting point, not calibrated across models. Document retrieval indexes are separate. GET/PUT `/api/ontology/ranking` reads/saves the profile; POST `/api/ontology/context-search` accepts a per-query `profile` override. Example:
```json
{
  "agent_ranker": "auto",
  "weights": {"lexical": 35, "semantic": 28, "authority": 20, "freshness": 4, "feedback": 5, "graph": 5, "usage": 3},
  "min_cosine": 0.35,
  "min_lexical_coverage": 0.15,
  "freshness_half_life_days": 90
}
```
Weights can be 0–100; active weights are normalized per ranker. At least one supported weight must be positive. BM25 is an unweighted baseline. Under **Data Agent → Conversation settings**, opt in to draft Page authoring before starting a conversation; agents cannot publish or certify.

For a local MCP client, with Vhin running on loopback:

```sh
uv run --extra mcp python scripts/ontology_mcp.py
```

Configure the client's stdio command as `uv` with arguments `run --extra mcp python scripts/ontology_mcp.py` and working directory the Vhin checkout. By default it exposes read-only search, asset info, snippet source inspection and domains. Set `VHIN_MCP_ALLOW_WRITE=on` in the MCP client's environment to expose draft creation and feedback. This adapter trusts the local workspace operator; do not expose the API to untrusted networks.
