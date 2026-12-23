# Algorithms and component responsibilities

Vhin is a systems-integration project, not a new ML model or agent algorithm.
The algorithms below are delegated to actual open-source components; Vhin adds
scope enforcement, source/result identity, orchestration of API calls and UI.

| Function | Actual implementation |
| --- | --- |
| Ontology tokenization | Unity KnowledgeTokenizer: Unicode NFKC normalization, case folding, word boundaries, compound splitting. |
| Retrieval | Unity KeywordRanker: inverted term postings, conjunctive distinct-query-term matching, highest field tier per term, exact asset-name/title/description/body priority. The exposed score is 1000×exact + 100×title terms + 10×description terms + body terms; rank comparator is lexicographic in those tiers. Not BM25, dense embeddings or hybrid RAG. |
| Authorization / domain context | UC's native permissions and inherited tags; Vhin's profile allowlist and domain intersection filter native results. UC READ credential check before local Parquet access. |
| SQL analytics | DuckDB's vectorized relational engine: projection, filtering, group aggregation, joins, ordering; optimizer chooses physical plans. No hand-coded query engine. SQL AST statement classification, locked external access and process/output boundaries guard execution. |
| PDF layout understanding | Docling Heron layout detection and TableFormer table structure recognition; native PDF text and table extraction with page provenance, CPU inference. No OCR or custom training in current scope. |
| Document indexing | Per-page deterministic external ID, actual native source/run/merge/finish lifecycle and linked UC table. Native Unity tokenizer and ranker index those snippets. |
| Persistent context | Omnigent session persistence and public events; authoritative knowledge lives in UC snippets/pages. No automatic user-message-to-memory writes, custom summarizer, vector memory, or RAG chain. Actual Codex turn/context behavior remains unverified. |
| Chart encodings | Validated result column selection, finite numeric checks and direct ECharts encoding; rejects illegal series. No generated/fabricated numbers. |

Inspected source evidence: pinned Unity commit's
`server/src/main/java/io/unitycatalog/server/service/knowledge/{KnowledgeTokenizer,KeywordRanker}.java`,
`server/src/main/java/io/unitycatalog/server/mcp/ServerKnowledgeAccess.java`,
and the pinned demo `examples/knowledge-demo/eval/sql_tool.py`.
Docling's local downloaded Heron and TableFormer model cards identify the
layout and table models. See [dependency matrix](dependencies.md). These
are descriptions of the implemented component algorithms, not claimed
novel methods or measured performance. The proposed controlled comparison in
[evaluation.md](evaluation.md) awaits a model credential.
