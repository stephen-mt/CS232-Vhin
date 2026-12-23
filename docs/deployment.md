# Deployment

The application container runs FastAPI, Unity Catalog JVM, Omnigent, DuckDB and
Docling. The model container runs a checksum-pinned local llama.cpp/GGUF model.
Both run unprivileged on an internal network; only localhost:8000 is exposed.

## Run

Requires Docker Engine, Compose v2, x86-64; recommended 16 GB RAM and 30 GB disk.

```sh
docker compose up --build -d
docker compose ps
docker compose logs -f app model
```

Open http://localhost:8000 when healthy. Initial build downloads dependencies and
weights; subsequent runs reuse persistent state. No cloud API key is needed.
The local mode must pass actual Omnigent/MCP/model preflight before enabling chat.

```sh
docker compose exec app .local/omnigent/.venv/bin/python scripts/smoke_agent_e2e.py
```

This checks genuine grounded SQL, conversation follow-up and model-created
chart artifacts. If it fails, inspect the logs rather than demoing fake answers.
For SQL, knowledge, PDF and manual visualization without model inference:

```sh
VHIN_MODE=off docker compose up --build -d --no-deps app
```

`/data/vhin` holds service logs; failed preflight logs are under
`/data/vhin/preflight`. Review/sanitize logs before sharing. Compose volumes
`application` and `catalog` retain sessions, artifacts (including charts), uploads,
PDFs and ontology; `model-key` contains the private local credential. Catalog
bootstrap runs once; native credentials renew automatically.

```sh
docker compose down
```

Do not remove volumes unless deliberately resetting the workspace. The local
operator is trusted; this is not an internet-facing server.

## Verification

Compose CLI v2.39.4 and the official Compose JSON schema validated the stack.
The native launcher passed actual service and persistence tests in development;
Docker Engine was unavailable there. Container build, browser visuals and
the integrated model-turn acceptance must still be checked on a Docker host.
