# Architecture

Status: proposed application composition, grounded in source inspection on
2026-12-23. No runtime compatibility or production readiness is claimed.

```mermaid
flowchart TD
    UI[React analytical workspace] -->|REST / SSE| API[Thin FastAPI adapter]
    API -->|Supported HTTP / SSE client| O[Omnigent sessions and events]
    O --> C[Omnigent supported harness: Codex target / openai-agents experiment]
    C --> M[One compatible model endpoint]
    C -->|Omnigent tool bridge| T[Approved analytical tools]
    T -->|Streamable HTTP MCP| U[Unity Ontology / Unity Catalog]
    T -->|SQL MCP| Q[Isolated DuckDB worker]
    Q --> D[Registered CSV / Parquet data]
    API --> P[Docling PDF processing]
    P -->|Supported knowledge-source sync| U
```

These are ownership boundaries, not a commitment to one container per box.
Deployment topology and endpoint bindings must be proven in M1. Use local isolated
service state for feasibility. No polished UI or speculative service scaffold.

## Ownership and invariants

Omnigent owns session lifecycle, persistence and conversation history. Its
selected upstream harness owns
the working context and agent loop. Unity Ontology owns semantic business memory;
conversation history and generated claims never automatically become authoritative
knowledge. DuckDB owns analytical execution; Docling owns document extraction.
Vhin owns user configuration, dataset allowlists, original document storage,
application artifacts and the analytical experience. Do not replicate upstream
session or ontology databases.

Model credentials stay server-side. A model cannot control privileged infrastructure.
SQL access must enforce dataset allowlists, read-only statements, no arbitrary
filesystem/network/extension access, time/output limits and process isolation.
Native harness shell/filesystem access must not bypass this boundary. Dataset IDs,
not host paths, are exposed to agents. Authorized users review drafts before publish.
Chart fields, types, units, ownership and result IDs are validated against stored
execution results; never evaluate generated JavaScript or invent plotted values.

## Integration findings to verify

**Unity Ontology.** The inspected branch exposes
`/api/2.1/unity-catalog/mcp/ontology` using Streamable HTTP. Its five documented
tools are `ontology_search`, `ontology_get_asset_info`, `ontology_list_domains`,
`ontology_create_page`, and `ontology_submit_feedback`. Discover live schemas
before building a client. Search is keyword based, not the custom hybrid retrieval
used in Elu. Feedback is logged, not persisted as a learning store. Draft page
creation is separate from curator publication; pages and snippets have different
authorization rules. Source sync replaces a source's snippets. The document adapter
must therefore preserve stable source identity and provenance across resyncs.

**Omnigent/Codex.** The inspected `harness: codex` executor starts a persistent
`codex app-server`, bridges tools as `dynamicTools`, and has explicit native-tool
and web-search switches. `codex-native` is a separate integration, not an alias to
assume equivalent. The Python client describes typed HTTP/SSE session creation,
turn submission and events. Verify the actual event payloads, reconnect semantics,
errors, cancellation and persisted follow-up turns before defining Vhin's adapter.
Only public output, lifecycle and tool observations may reach the activity UI.

**SQL demo.** The source already parses one SELECT, copies permitted Parquet into
a read-only attached catalog, disables external access/spilling, locks configuration,
and applies a 30-second timeout and row limit. It is a starting point, not a complete
Vhin boundary: dataset scope, CSV support, byte limits, hard worker termination,
result identity/timing/types and controlled startup file access still need proof.
Its MCP wrapper is a small handwritten protocol loop; prefer the existing MCP SDK
when adapting it rather than creating another protocol implementation.

**Docling.** M3 uses the local CPU layout/table pipeline with native page
provenance, extracts text and tables, records failed extraction, and synchronizes
reviewed page snippets into Unity with original PDF citation and linked table.
No OCR or independent vector index. See [local application](application.md) and
[algorithms](algorithms.md).

## Lessons from Kur and Elu

Kur combines a custom graph, Gravitino metadata adapter, Trino guard and custom
thread/state services. Elu adds typed semantic contracts, immutable knowledge
releases, release-scoped lexical/vector rank fusion, a Groq/LangGraph loop, and an
approval-ticket query gateway. Its React UI separates tool activity, SQL inspection
and evidence results, with Recharts rendering result rows.

Keep the useful concepts: explicit types/units, source provenance, visible execution
status and inspecting the data behind a finding. Use upstream ontology governance,
Omnigent persistence and DuckDB instead of copying Elu's releases, retrieval,
orchestration or ticket infrastructure. ECharts remains the required renderer.
No top-level license file was found in either historical snapshot; no source code
has been copied. Any later reuse needs explicit ownership/license verification.

## Inspection sources

Commit IDs below identify evidence, **not tested dependency freezes**. Paths are
relative to their linked immutable tree. Archives were inspected outside Vhin;
neither historical repository was modified.

| Source snapshot | Files inspected |
| --- | --- |
| [Kur c3058d0](https://github.com/stephen-mt/Kur/tree/c3058d04817e21d3875ed4adbf33fd94039a21d0) | `README.md` and listed component structure |
| [Elu 7630f4e](https://github.com/stephen-mt/Elu/tree/7630f4e4dd69679dad026bdcf86164d457d7f8a2) | `apps/api/elu/semantic/{contracts,releases}.py`, `retrieval/ranking.py`, `agent/{graph,store}.py`, `query/gateway.py`, `apps/web/src/api.ts`, `features/ask/{AgentActivity,ResultChart}.tsx` |
| [Unity Ontology b71d00c](https://github.com/unitycatalog/unitycatalog/tree/b71d00c6a4ce56a24d05c8c3d056de25d1f749cf) | `docs/usage/ontology.md`, `examples/knowledge-demo/run_demo.sh`, `eval/{sql_tool,sql_server}.py`, `ai/knowledge/pyproject.toml` |
| [Omnigent 2f59362](https://github.com/omnigent-ai/omnigent/tree/2f593625cb5b90a39d8558c958d5db1713e0e608) | `pyproject.toml`, `LICENSE`, `omnigent/inner/{codex_harness,codex_executor,codex_worker}.py`, harness aliases/capabilities, `sdks/python-client/README.md` |

Also inspected the official [Omnigent programmatic interface](https://omnigent.ai/docs/programmatic),
[custom agent documentation](https://omnigent.ai/docs/use/custom-agents),
[Codex SDK documentation](https://learn.chatgpt.com/docs/codex-sdk), and
[Codex approvals/security documentation](https://learn.chatgpt.com/docs/agent-approvals-security).
Installed-version behavior takes precedence over assumptions from rolling docs.

## Open feasibility questions

1. Can the exact ontology server/demo build and run in this environment?
2. Which Omnigent/Codex versions are compatible, and which model credentials are
   authorized and available? A consumer subscription is not assumed API access.
3. Do native-tool restrictions actually hold with ontology and SQL tools enabled?
4. Are event payloads and persisted tool results sufficient for the analytical UI?
5. Does the isolated SQL interface enforce all requested boundaries?

Gate 1 requires measured evidence and owner approval; this document alone does
not pass it. See [ADR 0001](adr/0001-compose-existing-owners.md).

Detailed API findings: [M1.01 upstream inspection](upstream-inspection.md).


### Owner-approved local harness experiment (2026-12-24)

One explicitly configured model endpoint per run. The local route is
Omnigent's existing openai-agents SDK executor → llama.cpp Chat Completions
→ pinned Qwen3 4B GGUF. Omnigent still owns running sessions, tool dispatch
and persistence. The application does not implement provider protocol
translation or a standalone agent loop. Codex remains the target for a
compatible host. The local CPU endpoint has passed direct model probes; the
Omnigent harness preflight is blocked by VM Unix socket creation, not passed.
