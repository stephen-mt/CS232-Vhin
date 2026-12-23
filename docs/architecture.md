# Architecture

Vhin is a local, single-owner analytical workspace. A description-driven agent
selects tools according to the question, observes their results, and may
iterate, clarify, or abstain. There is no intent classifier, question-to-SQL
template library, fixed agent graph, or custom agent loop.

![Deployment architecture](../assets/deployment.svg)

| Component | Responsibility |
| --- | --- |
| React / TypeScript / ECharts | Analyze, Agents and Knowledge interfaces; inspect results, charts and sources. |
| FastAPI + MCP SDK | Profiles, scoped tools, artifact persistence, REST and public SSE events. |
| Omnigent + openai-agents | Native agent bundle registration, model-directed tool execution, session lifecycle and conversational context. |
| llama.cpp + Qwen3 4B | One authenticated local model endpoint (CPU default, optional CUDA). Codex remains a future compatible harness target. |
| Unity Catalog OSS ontology | Native domains, pages, snippets, links, authorization, retrieval and publication. |
| DuckDB | Read-only relational execution on registered CSV/Parquet data. |
| Docling | Text/layout/table extraction with PDF page provenance. |

## Algorithms and boundaries

- **Retrieval:** native Unity KnowledgeTokenizer uses Unicode NFKC, case
  folding and word/compound splitting. KeywordRanker uses inverted postings,
  conjunctive distinct-term matching and exact/title/description/body field
  tiers (exposed score: 1000/100/10/1 weights; comparator is lexicographic).
  Vhin filters native top-ten results by readable datasets and selected
  domains, hydrates published pages, preserves rank and signals partial results.
  It does not implement embeddings, BM25, a vector index or graph traversal.
- **Agent and memory:** the harness/model decide the next tool call from
  descriptions and observed outputs. Omnigent retains conversation context;
  Unity retains authoritative business context. The six MCP tools provide
  schema discovery, ontology search/details, SQL and chart creation. Native
  `tool_groups` opt-outs omit unrelated framework browser, scheduling,
  project, policy-editing and writable memory tools; session context stays
  native. No automatic promotion of generated answers to durable knowledge.
- **SQL:** DuckDB chooses relational plans for filters, joins and aggregates.
  Native READ authorization, approved dataset loading, SELECT-only parsing,
  disabled external access, CPU/memory/wall-clock and result limits
  constrain execution. Each query produces a persisted result ID.
- **Multimedia:** Docling uses Heron layout detection and TableFormer table
  recognition; page provenance is verified. Reviewed snippets link the original
  PDF page and UC table. OCR/scanned-only PDFs are outside scope.
- **Visualization:** a model may choose a chart and real result columns via
  MCP; the server verifies profile ownership, finite values, complete/grouped
  pie data and valid encodings. ECharts renders actual data. Manual charting
  uses the same validator; no generated chart code or invented values.

## Upstream and scope

Pinned Unity Catalog ontology commit `b71d00c6a4ce56a24d05c8c3d056de25d1f749cf`
and Omnigent `2f593625cb5b90a39d8558c958d5db1713e0e608` are Apache-2.0;
see the [Dockerfile](../Dockerfile) and model installer for dependency pins.
DuckDB, FastAPI and React use MIT; ECharts uses Apache-2.0; llama.cpp uses
MIT. Model weights have their own license/notice obligations. Unity's tokenizer
and ranker are in `server/src/main/java/io/unitycatalog/server/service/knowledge`;
SQL engine in `examples/knowledge-demo/eval/sql_tool.py` of the pinned tree.

Native ontology is a prototype, not feature parity with a managed platform.
Search recall after filtering, model correctness and isolation are not
production-certified. No enterprise writes, multi-tenant authentication,
custom memory infrastructure or audio/video ingestion.


The architecture marks are sourced from the pinned [Simple Icons](https://github.com/simple-icons/simple-icons/tree/8bfa5320cbdd23ae5160ec5bb74e8464d1f48480)
collection (CC0) and the upstream
[Omnigent](https://github.com/omnigent-ai/omnigent/blob/2f593625cb5b90a39d8558c958d5db1713e0e608/editors/vscode/media/omnigent-icon.svg),
[Unity Catalog](https://github.com/unitycatalog/unitycatalog/blob/b71d00c6a4ce56a24d05c8c3d056de25d1f749cf/ui-new/web/public/favicon.svg)
and [Docling](https://github.com/docling-project/docling/blob/1e2a3945af208aed7074a92f6db3228ffa04b90e/docs/assets/logo.svg)
repositories. They identify dependencies, not endorsements. Regenerate the
self-contained SVG with `python3 assets/render-diagram.py` (Graphviz required).
