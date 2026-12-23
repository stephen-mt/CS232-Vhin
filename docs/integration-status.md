# Integration status

Evidence levels: **planned**, **source inspected**, **runtime verified**, **blocked**.
A mock or version command never establishes runtime integration. Gates 1, 2 and 3 are pending; owner authorized independent implementation through M3.

| Integration | State | Evidence / next proof |
| --- | --- | --- |
| Docker Compose deployment | Config validated | Actual CLI config and official schema passed; multi-stage images/run require owner-machine verification |
| Repository workflow | Runtime verified | M0.01–M0.03 separately committed, pushed, remote hashes matched |
| Unity Ontology server | Runtime verified | Exact source packaged; isolated authorized JVM demo server readiness passed; catalog load separate |
| Retail demo/catalog | Runtime verified | Authorized demo loaded customers/orders/refunds; native sync created 15 wiki snippets; RDF imports pending; native draft/publish lifecycle tested |
| Ontology MCP | Runtime verified | Native HTTP MCP discovery (5 tools), analyst search and orders asset lookup passed; native draft/publish visibility passed in M3 |
| Omnigent server/session API | Runtime verified | Loopback info/agents 200, typed create/get/list-items after real server restart; no inference |
| Codex harness/model | Blocked | Local model endpoint proven; Codex sandbox fails under VM kernel |
| Local Qwen3 / llama.cpp | Runtime verified (endpoint only) | Responses + Chat Completions function calls; grounded fixture follow-up |
| Omnigent openai-agents | Blocked | Actual host/session/runner + MCP discovery pass; harness subprocess Unix socket denied; preflight prevents enabling |
| Runtime event stream | Source inspected | Capture public lifecycle/tool/answer events; test errors and persistence |
| SQL MCP/DuckDB | Runtime verified | Synthetic engine smoke and real stdio MCP: orders count 5000; refunds denied; Vhin M2 worker applies CPU/wall/output bounds and allowlist; live API count and denial passed |
| End-to-end analysis | Planned | One business question grounded in retrieved definition and actual SQL results |
| PDF/Docling sync | Runtime verified | Actual 2-page PDF text/table extraction, operator-confirmed native snippet sync and retrieved page citation |
| UI/chart artifacts | Runtime verified (API/build) | React/ECharts build, actual persisted SQL results and chart values; actual CSV/Parquet upload registration; interactive browser verification pending |
| Controlled evaluation | Planned | M4; no measured results yet |

## Open risks

- Takeover VM uses the pinned Omnigent 0.28.0.dev0 source/SDK. Model-run compatibility still unverified.
- Ontology is an OSS prototype: keyword retrieval and authorization differ from
  managed products. Feedback is not a durable store. Native DRAFT/PUBLISHED lifecycle and analyst retrieval visibility verified; RDF import remains pending.
- Native-tool switches exist in source but effective enforcement is unproven.
- Authenticated local endpoint verified with actual Responses and Chat Completions function calls. VM blocks harness subprocess isolation; owner must run the preflight on a compatible machine. No hosted provider credentials used.
- Native search returns a bounded top-ten before profile filtering; recall and keyword behavior have not been evaluated. No local reranker.
- PDF blocks with ambiguous multi-page provenance are refused; scanned-only PDFs and OCR remain unsupported. No arbitrary percentage chart from truncated or ungrouped rows.
- Demo SQL has useful restrictions, but Vhin's dataset, process, byte and artifact
  boundaries are implemented and basic denials tested. Demo security is not a production claim.

Record exact blocker and owner action here when a feasibility experiment fails.

Partial installation and isolated engine results: [feasibility experiments](feasibility.md).
