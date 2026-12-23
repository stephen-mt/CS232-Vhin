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
