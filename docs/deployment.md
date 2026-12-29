# Deployment

Follow the [README](../README.md). Dependencies are locked; Torch/TorchVision use CPU wheels. Ingestion may fetch Docling/OCR models on its first job and local embeddings may fetch model weights on first index. Allow several GB of disk and enough RAM for CPU ingestion (the Compose ingest service has a 4 GiB limit). The operator verified V2 Compose boot; the commerce rebuild must be validated on the target host. Run the smoke command from README after services report ready.

| Setting | Purpose |
|---|---|
| GEMINI_API_KEY, GEMINI_MODEL | Native function-calling chat |
| GEMINI_EMBEDDING_MODEL | Optional cloud embeddings |
| GEMINI_VISION_MODEL | Optional cropped-element summaries |
| EMBEDDING_PROVIDER | gemini (default) or local_cpu |
| LOCAL_EMBEDDING_MODEL | Supported FastEmbed model; BAAI/bge-small-en-v1.5 verified for English |
| VHIN_AUTO_LEARN | on to enqueue successful raw SQL from single-domain agent profiles; default off |
| VHIN_LEARN_DAILY_LIMIT | Automatic model requests per day, default 8 (0–50) |
| VHIN_MCP_CLIENTS_JSON | Optional map of client names to profile IDs, bearer-token SHA-256 digests and write policy |
| VHIN_AUTO_INDEX | on to periodically index; default off |
| VHIN_OCR | on (default), off for digital-only PDFs |
| VHIN_SQL_TIMEOUT | Worker query wall time in seconds, default 10 |

For key-free retrieval, configure local_cpu, set a local embedding model, recreate ontology-mcp, and index from the Pages & domains page or enable auto-indexing. The English example produced real 384-dimensional vectors in the VM. Chat still requires Gemini. Configuration status is not a live capability or quota check.

Only the API is published, at http://127.0.0.1:8000. Ontology REST/MCP (:8011, /mcp/) and DuckDB (:8012) are internal services. The worker has no egress. API and ontology are dual-network services; ingest uses app_net. Only the trusted owner should access the UI or service APIs. Workspace roles are local views, not authenticated identities. The scoped MCP endpoint below is separately authenticated; it does not protect the owner UI. Do not expose them as authenticated multi-tenant services. Use public/synthetic data with cloud providers.

## Bundled fixture upgrade

Run `docker compose up --build -d --remove-orphans` after pulling. The warehouse image is regenerated with the new relational fixture, not a write to a live database. Existing SQLite volumes and conversations are preserved; the added domains, Pages, snippets and profiles are installed once on recognized commerce snapshots. The new snapshot ID distinguishes new results from older ones. The fixture does not overwrite existing IDs or install into custom snapshots. A full rebuild is required; restarting an old warehouse image is insufficient.

Run `python3 scripts/demo_eval.py --output commerce-validation.json` against the ready API, then import the JSON in Evaluation. If the workspace was customized, intentional changes to the demo conflict or permissions can change the checks.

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

The same benchmark is included in the ontology container and writes to an explicitly chosen path. Select --dense only with a configured embedding provider; it fails on unavailable vectors instead of returning a mislabeled dense result. Graphviz (dot) generates the SVGs from their DOT sources; the renderer embeds the existing tool icons. Vite proxies /api to port 8000. For separate local processes override VHIN_WAREHOUSE_URL, VHIN_ONTOLOGY_URL and state paths. A trusted MCP client can attach inside the internal network with explicit scope. Vhin does not implement the managed OAuth/service-principal contract.


## Scoped MCP clients

The optional endpoint is `http://127.0.0.1:8000/ontology/mcp/` (Streamable HTTP). It exposes the five ontology operations, with scope and retrieval mode resolved from a server-configured profile, not client-supplied scope. No token configuration means all requests return 401. The local browser owner APIs remain separate and trusted.

Generate a local token and SHA-256 digest (keep the token secret):

    python3 -c 'import secrets,hashlib; t=secrets.token_urlsafe(32); print("Token:",t); print("SHA-256:",hashlib.sha256(t.encode()).hexdigest())'

In .env (replace the digest; use a real existing profile ID):

    VHIN_MCP_CLIENTS_JSON='{"analyst":{"token_sha256":"REPLACE_WITH_64_HEX_DIGEST","profile_id":"retail","write":false}}'

Add another distinct client entry with its own digest/profile as needed. A write-enabled client can submit feedback or propose draft Pages (if the profile allows the tool); it cannot certify via MCP. Then recreate the API:

    docker compose up -d --force-recreate api

Configure a local MCP client to send `Authorization: Bearer <token>` to the endpoint. This is a local static-token policy boundary for MCP, not OAuth or a multi-tenant deployment. Never expose the owner REST API publicly; do not commit tokens or .env. Agent profiles constrain domains, datasets and tools. Domain hierarchy does not automatically grant child access. If an MCP client is hosted remotely, localhost refers to its own machine; this endpoint intentionally is not a public hosted service.


## Native visual retrieval

Use both Compose files to enable the optional CPU index:

```fish
docker compose -f compose.yaml -f compose.visual.yaml up -d --build
curl http://127.0.0.1:8000/api/health
```

The ontology service reads the existing evidence volume read-only and stores
versioned page matrices and model weights in its existing ontology volume.
The first Hugging Face model download may be substantial; CPU indexing runs
asynchronously, two pages at a time. The default checkpoint is
`ModernVBERT/colmodernvbert-hf`, as specified in the Transformers
[ColModernVBert documentation](https://huggingface.co/docs/transformers/model_doc/colmodernvbert).
The worker records the resolved immutable model commit; set `VHIN_VISUAL_REVISION`
to that commit for repeat runs. `VHIN_VISUAL_THREADS` defaults to 4.
The optional explicit alternative `VHIN_VISUAL_MODEL=vidore/colqwen2-v1.0-hf`
uses a substantially larger Qwen2-VL-based retriever and requires much more
host RAM; it is **not** an automatic fallback. The supplied images use the
locked CPU wheels. Host environments with compatible CUDA Torch can set
`VHIN_VISUAL_DEVICE=cuda`, but the Compose image does not contain CUDA Torch.
No claim is made that either checkpoint fits a 4 GiB GPU.

`native_visual.status` in the health response and administrator view reports
loading, indexing, ready, failed, empty or disabled. Missing weights or inference
failure never count as successful retrieval; the normal text path remains usable
while this optional index is unavailable. Do not reset volumes to activate it.
Return to the base stack using `docker compose -f compose.yaml up -d --build`.
When vision is explicitly configured, image inspection may send a selected
source page/crop to the configured Gemini chat model. Image vectors are not
sent to Gemini.
