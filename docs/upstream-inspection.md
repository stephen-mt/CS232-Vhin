# M1.01 — Upstream API inspection

Inspected 2026-12-23. Source snapshots and historical project findings are in
[architecture](architecture.md). These observations are not live integration tests.

## Unity Ontology

Snapshot `b71d00c6a4ce56a24d05c8c3d056de25d1f749cf`.
`server/src/main/java/io/unitycatalog/server/mcp/OntologyTools.java` defines:

| Tool | Required arguments | Relevant limits / behavior |
| --- | --- | --- |
| ontology_search | `search_query` | Optional `user_question` does not change ranking; `max_results` 1–10, default 5 |
| ontology_get_asset_info | `asset_type`, `asset_id` | Types: catalog, schema, table, knowledge_page; offset <=10000, page size 1–100 |
| ontology_list_domains | None | Optional token and page size 1–100; cursor pagination |
| ontology_create_page | `title`, `content`, `domain` | Draft only; optional UUIDv4 request ID, synonyms and up to 20 asset links |
| ontology_submit_feedback | `user_question`, `search_query`, `citations`, `feedback`, `outcome` | Logged acknowledgment; citation/feedback arrays <=50 each |

`OntologyMcpService.java` is the service boundary; discover live schemas rather
than treating this table as a replacement for MCP discovery. Results may include
page summaries, snippet bodies, links, ranks and a partial flag. Read a page's full
body/state through asset lookup before using it as an authoritative definition.

Search source: `service/knowledge/KeywordRanker.java`, `KnowledgeTokenizer.java`
and `persist/knowledge/KnowledgeSearchRepository.java`. Every distinct query term
must match; rank order prioritizes exact asset-name matches, title/synonym terms,
description/tag/asset terms, then body terms. The score uses 1000/100/10/1 weights,
while the comparator orders the tiers lexicographically. This is not vector search
or a learned reranker. Broad natural-language sentences can overconstrain retrieval;
the tool description recommends 1–3 keywords. Respect partial results and bounds.

Authorization must be exercised with real principals: published pages depend on
domain/state visibility; inaccessible table links can be hidden without hiding the
page. Snippet retrieval checks linked table permissions. Source sync/admin operations
must remain unavailable to ordinary agent tools. No managed-product parity assumed.

`ai/knowledge` provides Markdown-folder and CSV-glossary connectors, RDF import,
and source sync. Use its connector contract for future Docling records; preserve
page URLs/IDs and original files. No PDF connector has been tested yet.

## Omnigent and Codex

Current source snapshot `2f593625cb5b90a39d8558c958d5db1713e0e608` identifies
0.28.0.dev0. The installed executable and packages identify **0.9.0** (Python 3.12
isolated uv tool environment), with omnigent-client 0.9.0, FastAPI 0.141.1 and MCP
1.29.0. Keep these evidence sets separate. No global upgrade performed.

Current SDK files under `sdks/python-client/omnigent_client` expose:

- `OmnigentClient`, `sessions.create`, `create_from_agent_id`, `get`, `list_items`,
  `post_event` and `stream` over `/v1/sessions`.
- Registered-agent catalog reads at `/v1/agents`; source-backed agent bundles can
  be registered with the server's documented `--agent PATH` startup option.
- Input events post to `/v1/sessions/{id}/events`; live SSE uses
  `/v1/sessions/{id}/stream`. The SDK explicitly says this stream **does not replay
  history**. Reconnect must reconcile the persisted session snapshot.
- Response events and session stream envelopes are different interfaces. Inspect
  actual selected API events before implementing the normalization layer; do not
  infer event names from a different stream. Never forward reasoning deltas.

Both the installed 0.9.0 `omnigent/inner/codex_executor.py` and inspected current
source start `codex app-server` and use `dynamicTools`. The installed executor's
thread-start code disables `unified_exec` when tools are attached, and conditionally
sets `shell_tool=false` for `disable_native_tools`. That is not evidence that every
filesystem/native tool is disabled. Prove effective tool inventory and denials.
The current source has additional native-tool verification logic; do not claim it
exists in the installed version. No replacement harness has been selected.

Installed `omnigent server --help` confirms loopback host/port, explicit database
URI, artifact path, configuration and agent-bundle flags. `omnigent agent --help`
failed: there is no `agent` subcommand in 0.9.0. Do not invent registration commands.
Installed Codex reports 0.153.2. Authentication/model compatibility remains untested.

## SQL MCP and startup path

The demo exposes `run_sql(sql)`, `list_tables(catalog,schema)` and
`describe_table(full_name)`. It loads readable tables after UC READ-credential
checks; metadata discovery and data permission are distinct. Its result is
`columns`, `rows`, returned `row_count`, and `truncated`, or an `error`. Vhin's
result ID, executed SQL, duration, status, field types and access scope need an
application adapter. Preserve the actual evidence; do not wrap failures as success.

`SqlEngine` parses a single SELECT, attaches copied Parquet read-only, disables
external access and spill files, locks configuration, uses 1 GiB memory, a 30-second
thread timeout and a default 200-row limit. A timeout can leave a worker thread
alive. Process isolation, byte limits, CSV import and dataset allowlists remain
required work. The stdio MCP protocol loop can be tested as upstream before SDK
adaptation. Do not weaken these guards merely to get the demo running.

Initial server experiment: download the exact ontology archive from
`https://codeload.github.com/unitycatalog/unitycatalog/tar.gz/b71d00c6a4ce56a24d05c8c3d056de25d1f749cf`
into ignored local storage, extract it, then use its documented `./build/sbt
server/package` and `examples/knowledge-demo/run_demo.sh up --server-only` path.
The demo launcher uses `git ls-files etc/conf`, so a source archive alone is
not sufficient for its unmodified launch path. Use an explicitly documented
archive-compatible configuration-copy adapter or an owner-provided checkout; do
not initialize Git to conceal the difference. Inspect bind configuration and
isolate demo state before launching. Java 21 and uv
are available; server-only skips Rust/Bun UI builds. The Python package's demo
extra requests DuckDB 2.0.1; resolve it as upstream specifies before judging
compatibility. No demo reset may target unrelated existing state.
