# Deployment

Follow the [README](../README.md). Dependencies are locked; Torch/TorchVision use CPU wheels. Ingestion may fetch Docling/OCR models on its first job and local embeddings may fetch model weights on first index. Allow several GB of disk and enough RAM for CPU ingestion (the Compose ingest service has a 4 GiB limit). Full Compose boot is a target-host validation task. Run the smoke command from README after services report ready.

| Setting | Purpose |
|---|---|
| GEMINI_API_KEY, GEMINI_MODEL | Native function-calling chat |
| GEMINI_EMBEDDING_MODEL | Optional cloud embeddings |
| GEMINI_VISION_MODEL | Optional cropped-element summaries |
| EMBEDDING_PROVIDER | gemini (default) or local_cpu |
| LOCAL_EMBEDDING_MODEL | Supported FastEmbed model; BAAI/bge-small-en-v1.5 verified for English |
| VHIN_AUTO_INDEX | on to periodically index; default off |
| VHIN_OCR | on (default), off for digital-only PDFs |
| VHIN_SQL_TIMEOUT | Worker query wall time in seconds, default 10 |

For key-free retrieval, configure local_cpu, set a local embedding model, recreate ontology-mcp, and index from the Ontology page or enable auto-indexing. The English example produced real 384-dimensional vectors in the VM. Chat still requires Gemini. Configuration status is not a live capability or quota check.

Only the API is published, at http://127.0.0.1:8000. Ontology REST/MCP (:8011, /mcp/) and DuckDB (:8012) are internal services. The worker has no egress. API and ontology are dual-network services; ingest uses app_net. Only the trusted owner should access the UI or service APIs. Do not expose them as authenticated multi-tenant services. Use public/synthetic data with cloud providers.

## Custom snapshots

Create an immutable snapshot from trusted CSV or Parquet data:

    uv sync --locked
    uv run --locked python scripts/import_snapshot.py data/snapshot orders=/absolute/path/orders.csv customers=/absolute/path/customers.parquet
    docker compose down
    docker compose -p vhin-custom -f compose.yaml -f compose.snapshot.yaml up --build -d

The custom project uses separate volumes, disables retail bootstrap, and mounts its snapshot read-only. Create domains, scoped profiles and knowledge in UI. Import refuses to overwrite existing snapshots. Stop services before replacement; retain previous snapshots if result lineage matters. Add deployment-owned YAML in metrics/ and rebuild for custom certified metrics. There is no online CDC or connector synchronization.

## Persistence

| Volume | Writer | Contents |
|---|---|---|
| v2-ontology | ontology-mcp | Ontology DB, vector/model cache |
| v2-sessions | api | Profiles, history, results |
| v2-uploads | api | Original documents; ingest reads |
| v2-evidence | ingest-worker | Page rasters/crops; API reads |
| v2-models | ingest-worker | Extraction models |

V1 data is untouched; no automatic conversion. Back up volumes while services are stopped. Docker compose down preserves named volumes; down -v removes current project state. Documents have failed-job retry but no full delete/re-ingest lifecycle.

## Development

    uv sync --locked --extra ingest --extra local-embedding
    uv run --locked pytest -q
    PYTHONPATH=backend uv run --locked python evaluation/run.py --output data/evaluation.json
    python assets/render-diagram.py
    cd frontend
    npm ci
    npm run build

The same benchmark is included in the ontology container and writes to an explicitly chosen path. Select --dense only with a configured embedding provider; it fails on unavailable vectors instead of returning a mislabeled dense result. Graphviz (dot) generates the SVGs from their DOT sources; the renderer embeds the existing tool icons. Vite proxies /api to port 8000. For separate local processes override VHIN_WAREHOUSE_URL, VHIN_ONTOLOGY_URL and state paths. A trusted MCP client can attach inside the network with explicit scope; Vhin does not implement the managed OAuth/service-principal contract.
