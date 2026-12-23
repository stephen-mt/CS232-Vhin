# M1 feasibility experiments

## M1.02a — isolated upstream environments

The takeover VM cloned the existing Vhin repository at `35f5424`. It differs
from the owner's machine: Python 3.12.16, uv 0.13.15, Java 21.0.13.1 (initially
JRE only), Node 24.24.0, Codex 0.172.0-alpha.2; no Docker, buf or preinstalled
Omnigent. Do not confuse this environment with the original M0 inventory.

From the repository root, using the normal trusted TLS configuration of your
machine (on this VM Git required the supplied `SSL_CERT_FILE` CA bundle):

```bash
mkdir -p .local
git clone --filter=blob:none --no-checkout --single-branch --branch ontology \
  https://github.com/unitycatalog/unitycatalog.git .local/unitycatalog
git -C .local/unitycatalog checkout --detach b71d00c6a4ce56a24d05c8c3d056de25d1f749cf
(cd .local/unitycatalog/ai/knowledge && uv sync --extra demo --extra rdf --no-dev)

git clone --filter=blob:none --no-checkout \
  https://github.com/omnigent-ai/omnigent.git .local/omnigent
git -C .local/omnigent checkout --detach 2f593625cb5b90a39d8558c958d5db1713e0e608
(cd .local/omnigent && uv sync --locked --no-dev)

.local/omnigent/.venv/bin/omnigent --version
.local/unitycatalog/ai/knowledge/.venv/bin/python \
  scripts/smoke_sql_upstream.py --unity-root .local/unitycatalog
```

Observed: knowledge 0.1.0.dev0, DuckDB 2.0.1, RDFLib 7.6.0 installed; Omnigent,
client and UI SDK 0.28.0.dev0 from the **same** source commit using the upstream
lock. The smoke test uses actual Parquet and the upstream `SqlEngine.from_paths`:
sum = 100, write and multiple statements refused, external synthetic CSV refused,
and two-row truncation indicated. It deliberately does not mock a server or claim
catalog authorization, MCP, timeout termination, model access, or full SQL safety.

Java prerequisite: use a **JDK** 21 rather than Java runtime alone. The VM obtained
Temurin 21.0.13.1+2 from the official Adoptium release, verified the published
SHA-256, and extracted it inside ignored local storage. Sbt initially failed on
TLS then on an unavailable optional Unix-domain boot socket. The VM used an
isolated JVM trust store containing the VM-supplied CA (TLS verification retained),
and upstream sbt's supported `-Dsbt.server.forcestart=true` /
`-Dsbt.server.autostart=false` batch settings. Build/readiness are separate
evidence, not claimed by this checkpoint.

Privacy: Omnigent's default telemetry configuration attempted an external
connection on the first server-start experiment; the VM rejected it. Source
`omnigent/telemetry/{environment,client}.py` and `omnigent/server/app.py`
establish that `OMNIGENT_DISABLE_TELEMETRY=1` returns before creating the telemetry
client; confirmed by calling `is_disabled()` and checking that `get_client()`
remains None after `init_client(config={"telemetry": False})`. Use
`OMNIGENT_NO_UPDATE_CHECK=1`, `OMNIGENT_DISABLE_TELEMETRY=1`, and an isolated
configuration with `telemetry: false` before any server experiment. No credentials
or telemetry logs are committed. No inference request was made.

Gate 1 remains pending; installation and local synthetic SQL execution are not
equivalent to live ontology/server/session integration.

## M1.02b — UC build/ready and persisted Omnigent session

Unity Catalog `./build/sbt -batch -mem 3072 -no-colors server/package` completed
successfully with the pinned source, JDK 21 and verified CA trust. Sbt reported
123 s for the package task and generated `server/target/classpath`. A subsequent
upstream `run_demo.sh up --server-only --auth` launched the server and its own
readiness probe reported **ready** on port 18080. The first demo data-load attempt
then failed: HTTPX initializes the VM's configured SOCKS proxy and the optional
`socksio` dependency was absent. Installed socksio 1.0.0 in both isolated Python
environments (not a global install); HTTPX client initialization passed. Catalog
load/sync/MCP authorization are separate tests.

Omnigent: loopback-only startup returned HTTP 200 on `/v1/info` and `/v1/agents`
with opt-out enabled. Registered a synthetic Codex-harness agent, created an idle
session with the matching typed SDK, stopped/restarted the real server against
the same isolated SQLite DB, and fetched the same session ID/title plus its
empty items page. The following reproducible script independently repeated
those assertions:

```bash
.local/omnigent/.venv/bin/python scripts/smoke_omnigent_sessions.py
```

The script opts out of telemetry and updates, checks that telemetry creates no
client, uses a fresh ignored state/config directory and never invokes a model.
Session persistence is verified for metadata; multi-turn message history,
runner attachment, SSE, model authentication, and effective tool denials still
need live tests. No custom session database was introduced.
