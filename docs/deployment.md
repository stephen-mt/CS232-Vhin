# Deployment

Follow the [README](../README.md). The first build downloads locked dependencies; Torch/TorchVision use CPU wheels. The ingestion service may download Docling/OCR models on first use and caches them in v2-models. Allow several GB of disk.

| Setting | Purpose |
|---|---|
| GEMINI_API_KEY, GEMINI_MODEL | Chat, native function calls |
| GEMINI_EMBEDDING_MODEL | Cloud vectors, optional |
| GEMINI_VISION_MODEL | Cropped element enrichment, optional |
| EMBEDDING_PROVIDER | gemini (default) or local_cpu |
| LOCAL_EMBEDDING_MODEL | Supported FastEmbed model ID, e.g. BAAI/bge-small-en-v1.5 (English) |
| VHIN_AUTO_INDEX | on to periodically index; default off |
| VHIN_OCR | on (default), off for digital-only PDF |
| VHIN_SQL_TIMEOUT | Query wall time in seconds, default 10 |

For key-free dense retrieval, set EMBEDDING_PROVIDER=local_cpu and LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5, recreate ontology-mcp, and index from Ontology. First use downloads model weights. Actual chat requires Gemini. The English example model downloaded and produced real 384-dimensional vectors in the development VM.

Configuration status is not a live capability or quota check. Embedding failure explicitly falls back to lexical retrieval. Use public/synthetic data with cloud models.

## Custom snapshots

Create a fresh immutable snapshot from trusted CSV or Parquet data:

    uv sync --locked
    uv run --locked python scripts/import_snapshot.py data/snapshot orders=/absolute/path/orders.csv customers=/absolute/path/customers.parquet
    docker compose down
    docker compose -p vhin-custom -f compose.yaml -f compose.snapshot.yaml up --build -d

The custom project uses separate volumes, disables retail bootstrap, and mounts its snapshot read-only. Create a domain, a scoped agent and knowledge in UI. Import refuses to overwrite existing snapshots. Stop services before replacement; retain old snapshots if result lineage matters. Add deployment-owned YAML to metrics/ and rebuild for custom certified metrics.

## Persistence

V2 uses new named volumes for ontology, sessions, uploads, evidence and model cache. V1 data is untouched; no automatic conversion. Back up volumes while services are stopped. Docker compose down is non-destructive; down -v removes current project state.

## Development

    uv sync --locked --extra ingest --extra local-embedding
    uv run --locked pytest -q
    cd frontend
    npm ci
    npm run build

Override VHIN_WAREHOUSE_URL, VHIN_ONTOLOGY_URL and state paths for local processes. Vite proxies /api to port 8000. MCP endpoint is /mcp/ inside Compose. A trusted external MCP client may attach inside the network, supplying explicit scope. Do not publish MCP or SQL worker ports to untrusted clients.
