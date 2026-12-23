# Local deployment

The Compose stack consists of an application container and a CPU model
container. Both are unprivileged users on one internal Docker network; the
only published port is `127.0.0.1:8000`. The application container runs Vhin,
the pinned Unity Catalog JVM, Omnigent, DuckDB and a separate Docling Python
environment. Build the upstream dependencies and frontend during image build,
not at service startup. The model container contains the checksum-verified
local llama.cpp/GGUF artifacts. It creates a private random authentication key
in its own volume, shared read-only with the application.

## Start and validate

```sh
docker compose up --build -d
docker compose ps
docker compose logs -f app model
```

The first start can take several minutes. The application runs a real
model/Omnigent/MCP preflight before enabling inference. After it is healthy:

```sh
docker compose exec app .local/omnigent/.venv/bin/python scripts/smoke_agent_e2e.py
```

The check uses the synthetic retail data, creates a dedicated session, verifies
native ontology and SQL tool calls, a persisted result of 5,000 orders and a
second turn using the same conversation. It does not use a hosted model.

If a service exits, inspect the Compose logs and the application's persistent
logs. The latest catalog/runtime/API logs are in `/data/vhin`; a failed
preflight retains its isolated logs under `/data/vhin/preflight`. Use
`docker compose cp app:/data/vhin/catalog.log ./catalog.log` or the corresponding
runtime log if the container is stopped. Review/sanitize logs before sharing.

For analysis without inference (no model dependency required):

```sh
VHIN_MODE=off docker compose up --build -d --no-deps app
```

## Persisted data

`application` retains profiles, Omnigent sessions, query results, original PDFs,
registered uploaded datasets and extraction artifacts. `catalog` retains
Unity's database, sample data and signing state. `model-key` retains the
local model credential; do not export it. `docker compose down` preserves
all volumes. Removing volumes deliberately resets the workspace.

Sample catalog bootstrap is performed once and native credentials are renewed
before their expiry. Startup checks actual dependency readiness and shuts down
the service group if a child exits. The first seed is synthetic; uploaded data
is stored separately. This is not an internet-facing multi-tenant deployment.

## Verification status

The Compose configuration passed the official Compose JSON Schema and
Docker Compose CLI v2.39.4 `config -q`. The exact native catalog bootstrap and
launcher passed fresh M2/M3 regression and a restart-preservation check on
the development VM. Docker Engine is unavailable in that VM: neither the
container build nor running the Compose stack and complete model turn has been
verified yet. Run the above acceptance before treating the product as complete.
