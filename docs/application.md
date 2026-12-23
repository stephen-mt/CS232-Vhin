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
uv pip install --python .local/omnigent/.venv/bin/python duckdb==2.0.1 pytest==9.2.0 socksio==1.0.0 python-multipart==0.0.32
cd frontend && npm ci && npm run build && cd ..
bash scripts/run_local.sh
```

The recommended deployment is [Docker Compose](deployment.md). For the direct
local launcher, package Unity first with `(cd .local/unitycatalog && ./build/sbt -batch -mem 3072 server/package)`.
Open http://127.0.0.1:8000/; stopping the launcher stops the services.
For a live smoke test use `bash scripts/run_local.sh python3 scripts/smoke_vhin_api.py`.
All persistent artifacts and generated credentials remain in ignored local state.
Use the Java truststore options documented in feasibility for this VM if needed.

## M2 workflows

- **Analyze:** choose a profile, create/reopen an actual Omnigent session;
  manually execute a scoped SELECT and inspect its saved rows/metadata.
  The UI connects to the real upstream event stream. No fabricated messages.
- **Agents:** save a description, instructions, ontology domains, approved data.
  Restart the launcher to register the generated immutable harness bundle.
- **Knowledge:** search Unity's native ontology and inspect authorized table
  schemas. Import a bounded CSV/Parquet as a real Unity external table; it is
  granted to the demo analyst, but must still be included in an agent profile.

SQL uses the pinned upstream DuckDB engine in an isolated worker, 2 CPU affinity
on Linux where available, 6 GiB virtual-address limit (not reserved RAM), 20 s
CPU/25 s wall deadline, DuckDB 1 GB memory, 200 output rows and 256 KiB result
cap. It accepts a single SELECT, disables external access and spilling, and
loads only server-authorized, profile-approved local Parquet paths. This is a
local demo, not a hardened multi-user sandbox.

## M3 PDF evidence and charts

Install Docling in a **separate** local environment (CPU only), so Torch does
not affect the agent runtime. The tested VM combination was Python 3.12,
Docling 2.159.2, docling-core 2.110.0, Torch 2.16.0+cpu and torchvision
0.29.2+cpu. With network access to package/model repositories:

```sh
uv venv --python 3.12 .local/docling-venv
uv pip install --python .local/docling-venv/bin/python --index-url https://download.pytorch.org/whl/cpu 'torch==2.16.0+cpu' 'torchvision==0.29.2+cpu'
uv pip install --python .local/docling-venv/bin/python docling==2.159.2 docling-core==2.110.0 socksio==1.0.0
.local/docling-venv/bin/docling-tools models download layout tableformer -o .local/docling-models
```

The worker uses local artifacts, no OCR, no remote services, 20 MiB PDF / 30
pages, 150 s wall deadline, 2 MiB extracted output. Text and table blocks retain
native Docling page numbers. Nonempty blocks without exactly one valid page
are rejected rather than duplicated across citations. The user must review extraction and select a
readable table; each page syncs as a Unity native snippet with its source URL
and a RELATED_ASSETS UC table link. Domain membership is native inherited-tag
behavior, not a separate Vhin index. The original file link opens the actual PDF
at the cited page; links are local to this running instance.

In **Analyze**, render bar, line, pie, donut, scatter or KPI from a stored SQL
result; fields and numeric constraints are checked server-side. Pie/donut
requires a complete result with one row per category (aggregate in SQL). Table remains
the original rows. Chart rendering does not invent data or rerun SQL.
In **Knowledge → Review**, create native DRAFT pages and explicitly confirm
publication. These human operations use a local operator credential; the model
adapter has no publication tool.

Run the reproducible full live test (creates synthetic uploads, source and
published test page in the authorized demo's local state):

```sh
python3 scripts/generate_demo_pdf.py .local/fixture/retail-policy.pdf
bash scripts/run_local.sh python3 scripts/smoke_vhin_multimedia.py .local/fixture/retail-policy.pdf
```

This tests M2/M3 without inference. A mixed natural-language investigation
through the actual model/harness still requires a compatible host and
acceptance testing. Avoid real confidential data in the local demo.

## Experimental zero-cost inference (owner-approved)

The default launcher remains inference-off. Codex remains the architectural
target; its VM sandbox could not start. The pinned Omnigent implementation
also supports `openai-agents` with a provider configured for Chat Completions.
No custom agent loop or compatibility proxy is added.

On a Linux machine with functional Unix-domain sockets, enough RAM for the
2.5 GB quantized model plus the JVM and workers, and network access to the
public artifacts:

```sh
bash scripts/install_local_model.sh
bash scripts/run_local_model.sh .local/omnigent/.venv/bin/python scripts/smoke_local_model.py
bash scripts/run_local_model.sh bash scripts/run_local_agent.sh
```

The first smoke checks only the actual model endpoint. The final command
runs a real Omnigent + MCP fixture preflight and **exits on failure**, before
starting model-enabled Vhin. Separate local state, isolated host/server
environment, ephemeral loopback authentication, no ambient cloud credentials,
no paid fallback. The experimental app uses the real launch-host API to bind
a session; existing unbound sessions cannot send turns. Host readiness is not
proof of model completion. See [feasibility](feasibility.md) for the current
kernel restriction. Do not disable isolation to force the experiment through.
