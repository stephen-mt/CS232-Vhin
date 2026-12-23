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

## M1.03–M1.04 — native catalog, retrieval and authorized SQL MCP

After installing socksio locally, the authenticated upstream demo completed:
`run_demo.sh up --server-only --auth` loaded customers, orders and refunds,
created the demo analyst and granted access to orders and customers (not refunds).
Actual readiness returned HTTP 200. Admin-side native `run_demo.sh sync` reported
`CREATED 15` for the synthetic wiki. Use an admin token only for that authorized
ingestion step; ordinary probes use the generated analyst token file.

With the live demo already synchronized, run:

```bash
.local/omnigent/.venv/bin/python scripts/smoke_unity_mcp.py \
  --unity-root .local/unitycatalog \
  --analyst-token-file .local/uc-auth-state/analyst.token
```

Observed on a restarted authorized server, preserving the demo's own data:

- Native streamable HTTP MCP discovered five tools, including search, asset
  lookup and domain listing.
- Analyst `ontology_search("net revenue")` returned **Gross bookings** and
  **Average order value**, with `partial: false`. The direct Net revenue
  snippet was absent, consistent with its link to the inaccessible refunds
  table. This requires the agent to clarify/abstain rather than infer a missing
  metric definition; do not bypass the analyst's permissions.
- Native `ontology_get_asset_info` for `acme.sales.orders` succeeded.
- Actual upstream stdio SQL MCP discovered all three SQL tools. The analyst
  count over orders returned **5000**; the count over refunds returned an
  error. This is separate from the synthetic local-engine checks in M1.02a.
- Servers stopped with the upstream demo's `down` command; generated data and
  token files remain ignored. The scope of these proofs is the synthetic
  demo, not all authorization paths or all possible harmful SQL.

RDF import/curated page lifecycle, broader visibility tests, process-level
timeout/byte limits, CSV registration, and an actual Codex turn remain open.
The VM reports a Codex ChatGPT login, but its account/quota has not been
verified for Vhin; it has no dedicated `OPENAI_API_KEY`, `DATABRICKS_TOKEN`
or configured model base URL in its environment. The owner must select a
dedicated permitted endpoint/authentication route. Never copy host login
credentials or invoke an unrelated provider to claim Gate 1.

Gate 1 is **not passed** until the actual model/harness, tool restrictions,
public events, persisted turns, and end-to-end grounded answer all pass and
the owner approves the gate.

## M1.05a — proposed no-cost inference route (not verified)

Owner prefers a free model endpoint. Groq is the first candidate, not a frozen
dependency. Its [Responses API](https://console.groq.com/docs/responses-api)
is beta and covers function calling but lacks some OpenAI request fields
(including previous_response_id, store, include and prompt_cache_key at the
time of inspection). Its [rate limits](https://console.groq.com/docs/rate-limits)
list a Free Plan for openai/gpt-oss-20b and 120b; the owner's individual
organization limits and plan must be checked before sending a request.
The pinned Omnigent source configures Groq as chat wire by default, but
`_provider_codex_config_overrides` emits Responses for Codex >=0.137.
This combination therefore needs real compatibility evidence, not a blind
provider switch. Do not implement an API protocol translator or another harness.

The credential-free command performs no network calls:

```bash
python scripts/probe_groq_responses.py
```

The owner can create a key using the Groq console while remaining on the Free
Plan, then export `GROQ_API_KEY` in their own terminal via a secure input method.
Never paste it into Git, this documentation, or chat. After checking the plan,
explicitly issue the following two synthetic requests (no real Vhin data):

```bash
python scripts/probe_groq_responses.py --run
```

The probe tests function-call output and an SSE follow-up without relying on
previous_response_id. It never prints raw model output, reasoning, or keys,
and does not retry or switch to a paid fallback. It is not a Codex protocol
conformance test. On this VM GROQ_API_KEY is absent; only the no-network
and missing-key behavior was tested. If the real probe or Codex fails, stop
and obtain owner approval before selecting another **existing** Omnigent
harness (such as openai-agents) that matches the provider's transport.


## 2026-12-24 — Local inference experiments

No cloud key or paid inference was used. Pin llama.cpp release b13647 and
unsloth Qwen3-4B-Instruct-2507 Q4_K_M at revision
`a06e946bb6b655725eafa393f4a9745d460374c9`; see the SHA-256-checked
installer in `scripts/install_local_model.sh`. CPU only, 16,384 context,
one slot, authenticated 127.0.0.1 endpoint. Model weights are approximately
2.5 GB. Reproducible probes:

- `bash scripts/run_local_model.sh .local/omnigent/.venv/bin/python scripts/smoke_local_model.py`
  passed: real Responses function call, synthetic tool result 42 and grounded
  follow-up, real Chat Completions function call.
- Codex CLI 0.172.0-alpha.2 with fresh isolated HOME, local endpoint only,
  read-only sandbox: kernel denied bubblewrap netlink setup. Legacy Landlock
  option also refused because restricted app-server isolation requires
  bubblewrap. No sandbox bypass; no Codex model turn proved.
- Owner authorized testing Omnigent's supported `openai-agents` executor.
  `bash scripts/run_local_model.sh .local/omnigent/.venv/bin/python scripts/smoke_local_harness.py`
  connected the real Omnigent host, advertised harness, registered bundle,
  created a session via `list_launch_hosts` and `create_from_agent_id`,
  bound a real runner, discovered the synthetic MCP tool, submitted a turn.
  Runner's harness subprocess failed at Unix-domain socket creation:
  `PermissionError: [Errno 1] Operation not permitted`. No completed model
  turn through Omnigent; direct model probe does not substitute for it.
- Groq Responses beta remains unverified without owner-provided key and
  lacks several fields required by newer Codex (e.g. store and include).
  No cloud fallback, proxy or protocol shim introduced.

The preflight must pass on a compatible machine before Vhin starts the
experimental host. Guardrails, mixed investigations, public events,
multi-turn continuity and formal gates remain pending.

Upstreams: [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b13647),
[Qwen weight artifact](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF),
[Groq Responses documentation](https://console.groq.com/docs/responses-api).
