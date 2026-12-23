# Integration status

Evidence levels: **planned**, **source inspected**, **runtime verified**, **blocked**.
A mock or version command never establishes runtime integration. Gate 1 is pending.

| Integration | State | Evidence / next proof |
| --- | --- | --- |
| Repository workflow | Runtime verified | M0.01–M0.03 separately committed, pushed, remote hashes matched |
| Unity Ontology server | Runtime verified | Exact source packaged; isolated authorized JVM demo server readiness passed; catalog load separate |
| Retail demo/catalog | Runtime verified | Authorized demo loaded customers/orders/refunds; native sync created 15 wiki snippets; RDF/curated pages pending |
| Ontology MCP | Runtime verified | Native HTTP MCP discovery (5 tools), analyst search and orders asset lookup passed; draft/publish visibility pending |
| Omnigent server/session API | Runtime verified | Loopback info/agents 200, typed create/get/list-items after real server restart; no inference |
| Codex harness/model | Source inspected | Prove authentication, dynamic tools, native-tool restrictions and continuity |
| Runtime event stream | Source inspected | Capture public lifecycle/tool/answer events; test errors and persistence |
| SQL MCP/DuckDB | Runtime verified | Synthetic engine smoke and real stdio MCP: orders count 5000; refunds denied; process timeout, byte limits and application allowlist pending |
| End-to-end analysis | Planned | One business question grounded in retrieved definition and actual SQL results |
| PDF/Docling sync | Planned | M3 extraction and source-page provenance through native knowledge sync |
| UI/chart artifacts | Planned | M2/M3 live results, validated fields and inspectable sources |
| Controlled evaluation | Planned | M4; no measured results yet |

## Open risks

- Omnigent's installed 0.9.0 differs from the inspected development tree. Never
  implement an adapter from one version's documentation against another by guesswork.
- Ontology is an OSS prototype: keyword retrieval and authorization differ from
  managed products. Feedback is not a durable store. Test draft/public visibility.
- Native-tool switches exist in source but effective enforcement is unproven.
- Model endpoint access and authentication have not been tested. Takeover VM has no dedicated model credentials; owner must choose a permitted endpoint before testing model turns.
- Demo SQL has useful restrictions, but Vhin's dataset, process, byte and artifact
  boundaries remain unimplemented. Demo security is not a production claim.

Record exact blocker and owner action here when a feasibility experiment fails.

Partial installation and isolated engine results: [feasibility experiments](feasibility.md).
