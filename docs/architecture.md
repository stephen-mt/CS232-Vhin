# Architecture

Vhin is a single-owner analytical POC. The ontology implementation is independent; it does not depend on managed Unity Ontology or claim compatibility with its ranking algorithm.

| Service | Responsibilities | Persists |
|---|---|---|
| API | Native Gemini function calls, bounded loop, SSE, session/profile scope, certified metric compiler, chart/CSV | Session and result SQLite |
| Ontology MCP | Five Streamable HTTP tools; owner REST for domains, versions, relations, reviews and jobs | Ontology SQLite WAL, FTS5, vectors |
| Ingest worker | CPU Docling, PyMuPDF, optional crop-only vision, job polling | Original page rasters and crops |
| DuckDB worker | sqlglot AST checks; read-only connection and subprocess timeout; no egress | Immutable image snapshot or read-only host mount |

Only API publishes a loopback port. Internal endpoints are trusted service interfaces, not multi-tenant authorization. Each SQLite database has a single owning service.

## Knowledge and context

Domains contain versioned pages and extracted snippets. Each has a concept key, provenance, status, validity window, aliases, dataset links and evidence. Human review certifies drafts; superseding deprecates the prior certified version atomically. Independently certified versions of a concept surface as conflicts. Typed relations connect definitions and evidence.

An agent profile specifies domains, datasets, tools and retrieval mode. Scope is applied before candidate selection and in SQL execution. Sessions retain profile, turns, public tool events and results; the model receives bounded history and can inspect earlier results by ID. Feedback is unique per turn and never promotes knowledge automatically.

## Retrieval

1. Unicode normalization and identifier splitting; FTS5 BM25.
2. Optional Gemini or FastEmbed embeddings; exact NumPy cosine; model/variant/dimension/hash metadata.
3. Reciprocal rank fusion, 1/(60 + rank), over lexical and vector lists.
4. Query-personalized graph diffusion (24 iterations, restart 0.28) over scoped certified typed relationships. A bounded directly linked expansion set follows direct candidates.
5. OntoRank-lite bounded status, source, asset, feedback, graph and recency boosts. Return score breakdown, effective mode, vector coverage and conflicts.

Five retrieval modes enable lexical, dense, multimodal and authority ablations. Graph ranking is Vhin's own formulation. Missing embeddings are reported, not simulated. Exact dense computation targets small local corpora.

## Analysis and evidence

The model chooses native typed functions. No keyword-to-SQL router exists. Certified metric definitions and typed filter values compile to SQL; arbitrary assistant SQL passes the same AST allowlist, scope and execution limits. Results cap at 500 rows / 512 KB; at most 15 result rows enter a model turn. Charts validate actual columns. Answers attach validated IDs.

Docling extracts elements with page provenance. PyMuPDF/Pillow rasterize, normalize bounding boxes and crop tables/figures. Table Markdown/HTML are persisted; the UI displays safe text and original images. Unapproved extractions are drafts; vision enrichment is optional.

## Boundaries

No managed Unity Catalog, coding harness, local LLM daemon, RBAC/SSO, arbitrary generated code or enterprise data writes. Snapshot profiling is not a live catalog. Metric definitions are deployment-owned YAML; custom data requires custom definitions and reviewed knowledge.
