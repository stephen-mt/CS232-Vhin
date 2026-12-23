# Engineering log

## 2026-12-23 — M0.01: Repository inspection

- **Objective:** establish the reproducible starting point and working rules.
- **Baseline:** `/data/Vhin`, branch `main`, upstream `origin/main`, remote
  `https://github.com/stephen-mt/CS232-Vhin.git`. Initial HEAD and remote both
  `426c4de61a23aa78fe602c2817e424dd0cef8662` (`chore: initialize Vhin repository`).
  Working tree clean; only tracked file was the seven-byte `README.md`.
- **Instructions:** read the owner's engineering master specification. No
  `AGENTS.md` existed at `/`, `/data`, or the repository, and no nested instructions
  existed. Added repository instructions preserving its workflow and boundaries.
- **Changes:** `AGENTS.md` and this append-only engineering log.
- **Validation:** `git status --short --branch`, `git branch --show-current`,
  `git remote -v`, `git log -5 --oneline`,
  `git rev-parse --abbrev-ref --symbolic-full-name '@{upstream}'`,
  `git ls-remote --exit-code origin refs/heads/main`, `git rev-parse HEAD`,
  `git diff --check`, and `git ls-files` all succeeded. Local/remote baseline
  matched; no user modifications. Runtime inventory: Git 2.54.0, Python 3.13.5,
  Node 22.22.0, npm 10.9.4.
- **Tests:** none exist; application execution is not yet possible.
- **Limitations:** remote read verified; write capability will be established by
  this checkpoint's push. No dependency, integration, or model access tested.
- **Next:** inspect Kur, Elu, Unity Ontology and Omnigent source, then record the
  evidence-based scope and architecture (M0.02).

## 2026-12-23 — M0.02: Evidence-based scope and architecture

- **Objective:** lock the product boundaries against inspected upstream evidence.
- **Changes:** README, scope, logical architecture with canonical owners and
  source snapshot references, and ADR 0001. Studied Kur's documented structure
  and Elu's semantic releases, hybrid retrieval, agent loop, gateway, conversation
  types, activity and chart components. No historical code copied or modified.
- **Evidence:** GitHub commit API and immutable source archives for Kur `c3058d0`,
  Elu `7630f4e`, Unity Ontology `b71d00c`, Omnigent `2f59362`; official ontology,
  Omnigent and OpenAI documentation. Inspected actual SQL demo and Codex executor.
- **Validation:** `git diff --check` passed. Python local Markdown-link check
  passed (6 links across 4 files); key referenced source paths all exist in
  downloaded snapshots. Source confirms Codex app-server/dynamic-tools integration
  and native-tool switches; no live execution is claimed.
- **Tests:** documentation/source inspection only; application tests not available.
- **Limitations:** runtime startup, installed-version compatibility, authentication,
  tool restrictions and event payloads remain untested. Dependency commits are
  inspection evidence, not verified production pins. Historical reuse licenses
  unresolved; no reuse dependency introduced.
- **Next:** M0.03 minimal development commands, configuration example and ignore
  rules, without speculative application services.

## 2026-12-23 — M0.03: Minimal workspace conventions

- **Objective:** provide reproducible foundation checks without speculative services.
- **Changes:** Makefile (`help`, `check`, `doctor`), standard-library documentation
  link checker and tool inventory, ignore rules, credential-free `.env.example`,
  and README usage. Components are created only when needed.
- **Validation:** `make help`, `make check`, `make doctor`, `git diff --check`,
  and `git check-ignore` for local configuration, state, environments and tokens.
  All commands passed; 6 local links across 6 Markdown files valid. Explicit
  check confirms `.env.example` is not ignored. Inventory found Python 3.13.5,
  uv 0.8.22, Java 21.0.11, Node 22.22.0, npm 10.9.4, Codex 0.153.2,
  Omnigent 0.9.0 and Docker 29.5.3; `buf` missing.
- **Tests:** command smoke checks only; no application test suite yet.
- **Limitations:** doctor reports availability, not compatibility or credentials;
  link checker validates local files, not anchors or external URLs. Missing buf
  may affect a later upstream build. No service is started by these commands.
- **Next:** M0.04 dependency/integration matrices, evaluation protocol and ADR
  conventions with explicit unverified states.

## 2026-12-23 — M0.04: Supervisor-visible engineering records

- **Objective:** make integration progress, dependency uncertainty and evaluation
  requirements independently reviewable.
- **Changes:** dependency matrix, integration state/risk matrix, controlled A/B/C
  evaluation protocol, ADR conventions/index and README navigation.
- **Validation:** `make check` passed (11 local links across 10 Markdown files;
  staged/unstaged whitespace checks clean). Manually compared matrices against
  inspected source/version output; no untested component marked runtime verified.
- **Tests:** documentation validation only; application tests not yet available.
- **Limitations:** no dependency freeze or gate approval; no model call, server
  startup, document extraction or evaluation measurement has occurred.
- **Next:** M1.01 inspect concrete ontology schemas/search behavior and Omnigent
  registration/session/event/tool controls, then run isolated startup experiments.

## 2026-12-23 — M1.01: Concrete upstream API inspection

- **Objective:** identify real schemas, retrieval behavior, runtime APIs and launch
  requirements before integration code.
- **Changes:** `docs/upstream-inspection.md`, linked from architecture. Recorded
  ontology argument names/bounds, keyword ranking, caller authorization, sync
  semantics, SQL result/guard gaps, session/event endpoints and no-replay SSE.
  Inspected installed Omnigent 0.9.0 separately from current 0.28.0.dev0 source.
- **Validation:** source reads and `rg`; installed package metadata and CLI help;
  Python assertion of six SDK method names; `make check` (13 local links across
  11 files, whitespace clean). Initial assertion caught an incorrect `send_event`
  name; corrected it to source-backed `post_event`, then all six assertions passed.
  `omnigent agent --help` failed because that subcommand does not exist; documented
  supported server `--agent PATH` instead. No error concealed as successful startup.
- **Findings:** `codex` uses app-server/dynamic tools in both inspected versions;
  installed native-tool guard coverage must be tested. The ontology demo launcher
  requires Git-tracked config files, which source archives do not provide.
- **Tests:** source/CLI checks only; live MCP and runtime events still unverified.
- **Limitations:** no authentication test, model call, SQL execution or server yet.
  Gate 1 pending. No dependency frozen and no global tools upgraded.
- **Next:** M1.02 build the exact ontology source and verify isolated server
  availability, documenting any required archive-launch adaptation.


## 2026-12-23 — M1.02a: Isolated upstream installation and engine smoke

- **Objective:** resume on the takeover VM from the existing main branch without
  changing architecture or using a different upstream revision.
- **Changes:** [feasibility experiments](feasibility.md), reproducible synthetic
  Parquet/SQL smoke script, and updated evidence matrices.
- **Validation:** exact upstream checkouts; isolated knowledge demo/RDF environment;
  locked Omnigent install with matching client/UI SDK; real DuckDB 2.0.1 aggregation,
  write/multiple-statement/external-file denial and row truncation; verified
  Omnigent telemetry opt-out prevents creation of the client; `make check`.
- **Limitations:** the VM has no preinstalled JDK compiler/Docker/buf/Omnigent.
  Installed a verified JDK locally; SBT initially failed TLS and boot IPC, then
  began compilation with local CA trust and supported batch settings. First
  Omnigent server start was blocked by VM review for a telemetry/config request;
  opt-out was verified before any follow-up. Neither model nor catalog/server
  integration is declared verified. Gate 1 remains pending.
- **Next:** complete isolated UC build and startup; verify loopback Omnigent
  session operations with telemetry off; record independent outcomes.


## 2026-12-23 — M1.02b: Upstream runtime startup and session persistence

- **Objective:** establish real upstream server readiness and durable session
  metadata across a restart, without starting inference.
- **Changes:** reproducible isolated Omnigent session smoke script and runtime
  evidence in [feasibility experiments](feasibility.md).
- **Validation:** UC sbt server/package exited 0 (123 s; classpath generated);
  authorized upstream demo JVM reported readiness on port 18080.
  Omnigent with verified telemetry opt-out returned HTTP 200 for info/agents,
  created a registered Codex-harness session via SDK, restarted and fetched
  same ID/title and empty items. Reproducible script independently passed.
  First UC demo data load failed with HTTPX SOCKS dependency missing; socksio
  1.0.0 installed locally, HTTPX initialization passed. `make check`.
- **Limitations:** no end-to-end UC data/MCP proof yet; no model call or agent
  tools, multi-turn messages, SSE or runtime enforcement tested. Gate 1 pending.
- **Next:** complete demo data and native ontology MCP proof; then model
  authentication and real tool/event checks.


## 2026-12-23 — M1.03–M1.04: Authorized demo and live MCP smoke

- **Objective:** prove native UC retrieval and SQL MCP against the real
  synthetic retail catalog, not a mock or a separate knowledge system.
- **Changes:** reusable live MCP smoke script and updated evidence matrices
  and [feasibility experiments](feasibility.md).
- **Validation:** authenticated upstream demo `up --server-only --auth` exited 0,
  HTTP readiness 200, loaded customers/orders/refunds; native wiki sync
  reported CREATED 15. MCP discovered five tools, analyst search returned
  Gross bookings and Average order value, and native orders asset lookup
  succeeded. Real stdio SQL MCP discovered three tools; orders count 5000,
  refunds read denied. Reopened demo and ran the reusable smoke successfully.
  `make check` and Python compile checks passed.
- **Limitations:** RDF/curated pages, draft publication and comprehensive
  authorization/SQL resource restrictions remain pending; no model call,
  real runner/event stream, multi-turn inference or end-to-end answer. Owner
  must select permitted model credentials/endpoint; no host login copied.
  Gate 1 remains pending. No M2/M3 work is claimed or gate skipped.
- **Next:** native ontology page lifecycle/RDF proof, model/harness selection
  and real tool/event/turn testing; Gate 1 review before M2.

## 2026-12-23 — M1.05a: Free-provider compatibility probe

- **Objective:** investigate the owner's preference for a free inference
  endpoint without changing the locked harness or spending money.
- **Changes:** candidate Groq standalone Responses probe, credential-free
  environment template and [feasibility experiments](feasibility.md).
- **Validation:** inspected official Groq Responses/limits docs and pinned
  Omnigent provider routing; Python compile, default no-network probe, and
  absence-of-key failure checked. `make check`.
- **Limitations:** provider's Responses interface is beta and omits fields
  that Codex may require. No key is present in this VM, no external inference
  request was made, no paid fallback or harness change authorized/implemented.
- **Next:** owner selects free-plan credential route; run actual probe then
  end-to-end Codex tool turn and gate checks. Gate 1 pending.

## 2026-12-23 — M2.01: Local analytical application

- **Objective:** owner requested continuation through M3 even while the free
  model credential is unavailable; build independent, working application
  components without marking inference acceptance passed.
- **Changes:** FastAPI adapter, native ontology MCP/authorized datasets,
  immutable description-driven profile bundles, real Omnigent session API,
  public-event SSE adapter, isolated DuckDB SQL/result artifacts, bounded
  CSV/Parquet import, original React workspace, local launcher and smoke test.
- **Validation:** `PYTHONPATH=backend .local/omnigent/.venv/bin/python -m pytest -q backend/tests`
  (3 passed); `cd frontend && npm run build` (passed); live
  `bash scripts/run_local.sh python3 scripts/smoke_vhin_api.py` (exit 0):
  actual UC/Omnigent connections, profile registration, native retrieval,
  session create/reopen, turn refused without inference opt-in, orders count
  5000 and persisted result, refunds/external-file/write denied. First smoke
  found local request model annotation resolution and allocation failures;
  fixed annotation evaluation and 6 GiB virtual-memory ceiling plus CPU
  affinity (DuckDB still limits query memory to 1 GB). CSV conversion worker
  independently produced 2-row Parquet; live upload registration pending.
- **Limitations:** no model credentials, paid fallback, real agent turn or
  model-generated event evidence. Gates 1 and 2 remain pending; M3 independent
  implementation authorized by owner. Single-owner prototype, not multi-user.
- **Next:** M3 PDF extraction/sync, operator knowledge review, chart rendering
  from saved query results, live import tests.

## 2026-12-23 — M3.01: PDF evidence, chart artifacts and native review

- **Objective:** implement independently testable multimedia features through
  the owner's requested M3 without a paid or unverified model fallback.
- **Changes:** offline CPU Docling text/table extraction with actual page
  provenance; reviewed native per-page source synchronization, dataset link
  and original PDF endpoint; native DRAFT/PUBLISHED operator lifecycle; chart
  field/numeric validation against persisted SQL rows; ECharts renderer
  and PDF/review UI; reproducible standard-library synthetic PDF generator;
  [algorithms](algorithms.md), [launch](application.md), dependency and evidence docs.
- **Validation:** Docling 2.159.2 + local Heron/TableFormer weights extracted an
  initial synthetic two-page PDF including a return-window table. Full live
  `bash scripts/run_local.sh python3 scripts/smoke_vhin_multimedia.py .local/docling-fixture/retail.pdf`
  passed; repeated with `python3 scripts/generate_demo_pdf.py .local/docling-fixture/generated.pdf`
  and the generated PDF, exit 0. Both live launches executed M2 checks, exact
  SQL-to-chart values, rejected invented chart field, registered/authorized
  CSV and Parquet, extracted text/table and served original PDF, denied
  unconfirmed and unauthorized sync, finished native source run, retrieved
  real page citation. Second run additionally verified approved profile
  retains the PDF hit, customers-only profile removes orders-linked PDF,
  DRAFT not returned by analyst search, then PUBLISHED returned after
  explicit user-review confirmation. Unit tests 5 passed. TypeScript/Vite/
  ECharts build passed (821.56 kB minified JS; chunk-size warning).
- **Limitations:** model-driven mixed investigation, Codex runtime tool
  enforcement, live streamed model events, multi-turn continuity not tested
  because dedicated compatible credential is missing. Browser visual/
  interaction QA not performed. OCR/scanned-only PDFs unsupported;
  single-owner local demo, no production multi-tenant/security claims.
  Gates 1–3 remain pending formal acceptance; no M4 or release/tag.
- **Next:** configure owner's permitted free endpoint and verify Codex
  provider compatibility + native tool enforcement, complete mixed
  investigations and browser QA, review gate acceptance before M4.

## 2026-12-24 — M3 audit.01: Native retrieval and actual data scope

- **Changes:** removed hardcoded schema inventory; list native UC schemas/tables
  and recheck READ credentials. Hydrate search page summaries through native MCP
  detail, scope the published page and its asset/data-mapping links to readable
  approved table IDs/names and native domains, preserve upstream rank, mark
  partial results. No local index, score or invented context. Removed page
  creation from analyst MCP. Enforce actual native domain IDs on profiles.
  Detect partial DuckDB catalog loads rather than silently query them; reject
  unsupported import types rather than cast everything to text. Fixed the
  typed Omnigent session list adapter and loopback Host guard.
- **Validation:** 6 unit tests passed, `make check` passed. Live
  `bash scripts/run_local.sh python3 scripts/smoke_scope_audit.py`: M2 real
  services, retrieval/session lifecycle/SQL, unauthorized table/file/write
  denial; new native published pages with orders/customer links verified
  scoped API and stdio MCP search, direct detail allowed and other-page denied.
  First runs exposed typed list mismatch and MCP text-vs-structured result
  format in the smoke; corrected and repeated successfully.
- **Limits:** the native top-ten search is not domain-filtered upstream, so
  scoped recall may be incomplete; no alternate ranking. Single configured
  catalog and supported local Parquet storage, not arbitrary remote tables.
  Profile selection is not an identity or tenant authorization mechanism.
- **Next:** local model/harness feasibility and workspace UI.

## 2026-12-24 — M3 audit.02: Local inference feasibility and real host adapter

- **Changes:** owner-approved alternative Omnigent openai-agents experiment,
  retaining Codex as target/default. Pinned checksum-verified llama.cpp and
  Qwen3 CPU artifacts, authenticated loopback launcher, standalone model
  probe, actual Omnigent host/MCP fixture and fail-closed preflight.
  Profile bundles select one harness/provider; Vhin uses actual launch-host
  API, binds sessions at creation, rejects unbound/mismatched session turns.
  Isolate Omnigent server/host environment from ambient credentials.
  Public tool output result links are checked against same-profile persisted
  artifacts; extract actual native source links, never private reasoning.
- **Validation:** actual local Responses function call + grounded 42, actual
  Chat Completions function call passed. Separate Codex probe with isolated
  HOME failed bubblewrap and legacy Landlock restrictions. Omnigent
  openai-agents actual host connected, session/runner bound, MCP discovered;
  submitted turn failed when kernel denied Unix socket bind. Not a successful
  integrated model turn. Seven backend unit tests passed, `make check`
  passed, shell syntax/compile passed. Full live
  `bash scripts/run_local.sh python3 scripts/smoke_vhin_multimedia.py .local/docling-fixture/final-audit.pdf`
  passed: actual M2 and M3, including CSV/Parquet registration, PDF table,
  reviewed source and citation, native draft/publish, SQL and chart checks.
- **Limits:** experimental app launch path requires a passing real fixture;
  not verified in this VM. No cloud inference or paid fallback, kernel
  isolation unchanged. End-to-end analysis, source event stream from real
  model, post-restart multi-turn memory and security checks remain blocked.
  Gates 1–3 not formally accepted, no M4.
- **Next:** run preflight on a compatible Linux host, then actual Vhin
  mixed question/SQL/citation/continuity and scope acceptance.

## 2026-12-24 — M3 audit.03: Data workspace and trace inspector

- **Changes:** inspired by the owner's Elu activity/result separation,
  not copied code or a Databricks skin. Compact original slate/indigo
  workspace, separate SQL, actual public tool activity and source inspector.
  Remove fixed question suggestions, prefilled SQL and search query.
  Domain checkboxes and draft domain selector use actual native inventory;
  knowledge search can select an existing profile scope. Display configured
  harness and failed turns, reconnect SSE, guard stale session/profile result
  fetches and prevent cross-profile result selection.
- **Validation:** TypeScript/Vite production build passed (823.47 kB minified
  JS, 273.55 kB gzip, existing chunk-size warning). `make check` passed.
  Sandboxed Chromium launch in VM failed; visual/interactive browser
  acceptance remains pending. Real API M3 regression passed in audit.02;
  no claim of live model-driven UI events.
- **Additional fail-closed check:** actual
  `bash scripts/run_local_model.sh bash scripts/run_local_agent.sh`
  repeated host fixture and exited 1 before starting the Vhin services;
  local model did not substitute for blocked Omnigent execution.
- **Next:** browser acceptance and actual integrated agent turn on compatible
  owner machine; confirm gates before M4.

## 2026-12-24 — M3 audit.04: Prevent misleading document and chart provenance

- **Changes:** reject nonempty Docling blocks with missing/ambiguous multi-page
  provenance instead of duplicating a whole block into every cited page.
  Do not finalize a native sync as successful if an item merge is STALE.
  Pie/donut charts require complete results and unique category labels;
  aggregate in SQL rather than inventing a denominator or grouping in UI.
- **Validation:** 9 backend unit tests passed, including explicit ambiguous
  provenance, truncated pie and repeated category denial. Actual Docling CPU
  worker extracted the two-page synthetic fixture under stricter page
  validation (status success, expected native table). `make check` passed.
  Full live service regression passed in audit.02; not repeated after this
  narrower hardening step.
- **Limits:** OCR, cross-page multi-block citation representation, production
  authorization and actual integrated model turns remain out of verified
  scope. No milestone advancement.

## 2026-12-24 — Product.01: Activate profiles without restarting

- **Changes:** native Omnigent `POST /v1/agents` registers Vhin-generated
  bundles at save time; recoverable activation action for saved inactive
  profiles. No arbitrary browser-supplied bundle, no shell command from the
  profile. Default bundle still bootstrapped by server, new profiles retained
  as native user agents. Recheck current data/domain scope on activation.
- **Validation:** actual `bash scripts/run_local.sh python3 scripts/smoke_scope_audit.py`
  passed including newly created profile, registered by real API, session
  opened without restart; native scoped retrieval, SQL and unauthorized
  access regression passed. Nine backend unit tests, make check and the
  frontend production build passed.
- **Next:** Docker deployment and actual compatible-host integrated agent
  test. User requested local Docker validation rather than Actions.

## 2026-12-24 — Product.02: Compose deployment and runtime lifecycle

- **Changes:** Docker multi-stage Vhin image builds web assets and pinned
  Unity JVM/Omnigent/Docling dependencies; separate checksum-verified CPU
  model image. Unprivileged containers, internal network, only localhost
  web port published, persistent application/catalog/key volumes, model key
  read-only in app. No host credentials, no privileged container or Docker
  socket, no external runtime network. Native Unity server bootstrap uses
  upstream JVM launcher, sample loader/connector and actual permission API;
  seed once, refresh short-lived local analyst credentials atomically, do not
  recreate grants or reseed on every restart. Monitor actual dependency
  readiness and exit when a child fails. Model-enabled startup requires
  real Omnigent fixture; API checks actual local model health before turns.
  Add real mixed-agent and follow-up acceptance script for owner's machine.
- **Validation:** Compose official schema and checksum-verified Docker Compose
  CLI v2.39.4 `config -q` passed for local/off modes; shell syntax/compile,
  10 unit tests and frontend build passed. Fresh catalog/application state
  with revised native launcher passed full M2/M3 smoke, including native
  query/upload/PDF/source/review; restarted with existing state and confirmed
  sessions, query results, PDF documents and uploaded catalog datasets remained.
  Native llama.cpp readiness endpoint passed from actual backend probe.
- **Limits:** no Docker daemon in VM; actual image build, Compose container
  execution and complete harness/agent acceptance still require a compatible
  machine. Owner opted to test locally, no GitHub Actions added. No claim of
  production tenant isolation. Keep test/engineering evidence until integrated
  acceptance as owner requested; no gate or release advancement.

## 2026-12-24 — Product.03: Product-facing README

- **Changes:** README describes the product, one original vector architecture
  diagram, local setup, Compose start/logs/stop and persisted state; no course,
  milestone log, agent-instruction link or historical experiment narrative.
  The editable Graphviz source and rendered SVG are both tracked.
- **Validation:** rendered SVG to PNG and inspected layout and labels, including
  container boundaries, private model and volumes; local Markdown links and
  whitespace checked.
- **Hold:** do not delete AGENTS, feasibility evidence or the acceptance
  scripts until the owner verifies the actual Compose build and integrated
  inference as requested. The product-facing README no longer links them.
