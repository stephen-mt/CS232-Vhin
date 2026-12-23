# Local application (M2/M3)

This is a **single-owner, loopback-only** prototype using synthetic retail data.
The UI, API and authorized datasets run without model credentials; live model
turns are disabled by default. Do not enable inference until the M1 provider,
harness, MCP restriction and continuity checks are passed.

## Start the application

Follow [feasibility.md](feasibility.md) to prepare the pinned Unity Catalog and
Omnigent source builds and authenticated ACME demo. Then install the additional
application dependencies in the same isolated Omnigent environment:

```sh
uv pip install --python .local/omnigent/.venv/bin/python --no-deps .local/unitycatalog/ai/knowledge
uv pip install --python .local/omnigent/.venv/bin/python duckdb==2.0.1 pytest==9.2.0 socksio==1.0.0
cd frontend && npm ci && npm run build && cd ..
bash scripts/run_local.sh
```

Open http://127.0.0.1:8000/; stopping the launcher stops the three services.
For a live smoke test use `bash scripts/run_local.sh python3 scripts/smoke_vhin_api.py`.
All persistent artifacts and generated credentials remain in ignored local state.
Use the Java truststore options documented in feasibility for this VM if needed.

## M2 workflows

- **Analyze:** choose a profile, create/reopen an actual Omnigent session;
  manually execute a scoped SELECT and inspect its saved rows/metadata.
  The UI connects to the real upstream event stream. No fabricated messages.
- **Agents:** save a description, instructions, ontology domains, approved data.
  Restart the launcher to register the generated immutable Codex bundle.
- **Knowledge:** search Unity's native ontology and inspect authorized table
  schemas. Import a bounded CSV/Parquet as a real Unity external table; it is
  granted to the demo analyst, but must still be included in an agent profile.

SQL uses the pinned upstream DuckDB engine in an isolated worker, 2 CPU affinity
on Linux where available, 6 GiB virtual-address limit (not reserved RAM), 20 s
CPU/25 s wall deadline, DuckDB 1 GB memory, 200 output rows and 256 KiB result
cap. It accepts a single SELECT, disables external access and spilling, and
loads only server-authorized, profile-approved local Parquet paths. This is a
local demo, not a hardened multi-user sandbox.
