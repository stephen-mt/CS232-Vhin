# Architecture

Vhin is an independent, single-owner ontology-grounded analytical workspace. It implements a local versioned context layer, not the Databricks managed service or Unity Catalog OSS. See [evaluation](evaluation.md) for the feature-by-feature comparison.

## Deployment

The [deployment diagram](../assets/deployment.svg) reflects the four running services.

| Service | Responsibility | State |
|---|---|---|
| API :8000 | React delivery, native Gemini function loop, SSE, scope enforcement, certified metric compiler, result/CSV/chart validation | SQLite sessions, turns, public tool events, results; uploads RW and evidence RO |
| Ontology MCP :8011 | Five Streamable HTTP tools, owner REST, version review, typed relations, source jobs, learning, ranking and indexing | SQLite WAL, FTS5, vectors, source/evidence metadata, feedback, embedding cache |
| Ingest worker | Poll jobs, Docling layout/OCR, PyMuPDF/Pillow rasters and crops, optional Gemini crop summaries | Uploads RO, evidence/model cache RW; metadata committed via ontology REST |
| DuckDB worker :8012 | sqlglot AST checks, isolated read-only SQL in killable subprocesses, snapshot manifest | Image-baked or read-only custom snapshot; no persistent write volume |

Only API publishes a loopback port. API and ontology join both app_net and exec_internal; ingestion joins app_net only; DuckDB worker joins the internal/no-egress network only. Each SQLite database has one owning service. Scope is enforced in application retrieval and SQL. The optional loopback MCP gateway binds each bearer token digest to a server-configured profile, with read-only/write policy; browser role selection is only navigation, not authenticated per-user catalog authorization. Internal interfaces trust the local deployment and must not be published.

## Context engine

![Knowledge lifecycle and retrieval](../assets/context-flow.svg)

Domains contain versioned pages and extracted snippets with concept key, provenance, status, validity window, aliases, dataset links, and evidence. Domains may have parent domains; hierarchy is organizational and never grants access implicitly. Typed item-to-item relations include defined_by, computed_from, joins_to, supported_by, related_to and supersedes. These are local graph edges, not RDF/OWL axioms or inferred relationships.

Knowledge has separate lifecycles. Owners and explicit agent corrections create draft Pages for review. Newly ingested document elements and optional background SQL observations become immutable, active learned Snippets, eligible for scoped retrieval without certification. A source-managed snippet can be promoted to a draft Page with an optional existing concept key and explicit supersession target; source evidence and a supporting relationship are retained. Existing volumes migrate additively: historical draft/certified snippets retain their decisions. New successful ingestion under the same domain/filename retires earlier automatically learned snippets; a known partial replacement does not retire a prior complete extraction. Failed replacement and out-of-order jobs cannot retire newer ready sources. Processing quality, omitted elements and vision coverage are recorded separately from job completion. SQL snippets are tied to the observed snapshot and become stale when the snapshot changes. Curated Pages are never silently rewritten. Review certifies or rejects drafts. Superseding a certified definition deprecates its prior version atomically when immediate; for a future validity start, the old Page remains effective until that start. Concept keys normalize case and separator spelling (not semantic synonyms). If eligible certified pages share a normalized concept key and domain, a conflict is returned for matching top results and direct Page inspection; this is not semantic contradiction detection across arbitrary text or domains. Dated retired definitions can be retrieved within their recorded validity intervals; an undated legacy deprecation cannot be reconstructed. A validity filter is not a historical snapshot of the entire ontology. Supporting-source invalidation is surfaced without silently rewriting a certified Page.

### Retrieval

1. Normalize Unicode and identifiers; FTS5 BM25 over raw, text or media-enriched text. A connection-local FTS5 corpus is constructed from eligible items before computing BM25 so hidden domains do not alter document frequencies or visible ranking scores. This trades indexing work at query time for deterministic scope isolation.
2. Optionally embed text using Gemini or FastEmbed; scan compatible vectors with exact NumPy cosine (minimum similarity 0.30). Model, variant, dimension and text hash are recorded.
3. Fuse lexical and dense ranks by RRF, sum of 1/(60 + rank).
4. In authority modes, blend normalized RRF with inverse square-root direct rank to preserve stronger candidate relevance, then diffuse query-seeded relevance over scoped certified edges using weighted, bidirectional Personalized PageRank (24 iterations, damping 0.72). Add a bounded set of direct graph neighbors after direct retrieval candidates.
5. In authority modes, apply bounded certification, provenance kind, linked-asset, distinct citing-session count, signed feedback (30-day window), graph and recency boosts. An exact domain/concept match transfers the observation’s query relevance to its current certified Page before reranking. The Page uses its own authority, not the observation’s usage or freshness; conflicting certified Pages remain visible. Return the score breakdown, resolutions, vector coverage, effective mode and conflicts.

| Mode | Candidate evidence | Authority + graph |
|---|---|---|
| keyword_strict | Raw title/body, all query terms | No |
| hybrid_text | Text, synonyms, asset identifiers, lexical + optional dense | No |
| multimodal_hybrid | Text plus table Markdown and optional crop summaries | No |
| hybrid_authority | Text, lexical + optional dense | Yes |
| multimodal_ontorank | Media-enriched text, lexical + optional dense | Yes |

The media variants index textual representations, not pixels or joint image/text embeddings. Missing vectors yield explicit lexical fallback; vector coverage ratio is exposed for partial indexing. Certified status alone does not introduce unrelated candidates; explicit governed resolution applies only to matched learned domain/concept identities, not arbitrary semantic equivalence. This independent OntoRank-lite is not the proprietary Databricks ranking algorithm; weights and threshold are tuned on a small development corpus; no independent validation or managed parity is established. Current corpus cap: 10,000 knowledge items.

### Agent and shared knowledge

An immutable-in-use agent profile binds domain/dataset allowlists, tool names and retrieval mode to a session. The provider selects functions directly; there is no keyword router. The loop is bounded to nine steps/180 seconds; it receives up to eight completed question/answer pairs and six recent result summaries, and can inspect a saved result by ID within the same session.

The real internal MCP exposes ontology_search, ontology_get_asset_info, ontology_list_domains, ontology_create_page and ontology_submit_feedback. Their names correspond to the managed concepts, but schemas, permissions and behavior are Vhin-specific. The native agent can search, inspect and explicitly propose a draft. The native API records actual cited item and evidence IDs after completed turns, separated from search runs and explicit helpful/unhelpful feedback. Usage reports are idempotent by session/turn; query text is hashed, not retained in retrieval telemetry. Distinct cited sessions and signed feedback are bounded reranking signals, not measures of answer accuracy. Corrections can be stored as feedback or submitted for model-driven extraction. The owner can select a saved, scoped executed SQL artifact or corrected completed turn and request up to four structured proposals from Gemini. SQL learning sends the executed statement, dataset names and snapshot ID provenance, not result rows; feedback supplies only the explicit correction. Exact supporting quotations must exist in the source; semantic entailment is still reviewed by the owner. A SHA-256 of source content, kind, scope and snapshot provides transactional idempotency; identical normalized definitions in the same domain/asset scope are skipped. Original source and quote remain inspectable. New source versions do not silently invalidate existing certified knowledge. Drafts remain invisible to normal retrieval until certified. Opt-in background raw SQL extraction uses a durable bounded queue, an explicit daily model-call budget, actual saved statement/snapshot/table IDs and exact source quotations. Automatic snippets are observable (not certified), never generated from arbitrary assistant answers. Interrupted/failed extraction jobs are visible and not automatically retried. No fuzzy semantic deduplication or cross-session memory summarizer.

Certified metrics are deployment YAML with one base table, trusted SQL expression, allowed dimensions/filters and a date column. The worker also accepts scoped read-only SELECT through its AST/function allowlist. Result caps are 500 rows / 512 KB and a model result preview has at most 15 rows. Charts require actual columns. Certified metric execution rejects unresolved certified conflicts, locks default predicates and resolves the currently active scoped Page for the pinned concept and verifies its body hash against the YAML metric contract. A changed definition requires explicit contract review; it is not executed under stale SQL. It persists the definition snapshot checked at execution time alongside the result and exposes it to the agent. A structured final answer selecting that result automatically includes its actual definition citation; raw SQL and older results without provenance do not acquire inferred certified citations. Structured final output validates retrieved citation IDs and executed/inspected result IDs, but does not prove claim entailment; an unstructured provider answer can have no citations and is labeled unverified. Explicit data and document answers require a result or citation respectively. Explore can hand off one immutable result to a new same-profile conversation; it does not grant access to the source session. Snapshot identity hashes logical schema and sorted rows rather than physical DuckDB bytes.

### Evidence

Uploaded PDF/PNG/JPEG files (20 MiB) generate source-positioned evidence via Docling, PyMuPDF and Pillow. Original page images, table Markdown/HTML and available crops are persisted; optional crop vision produces text summaries. New nonempty extracted elements become active learned snippets, not automatic authoritative business rules. New ingestion keeps flat cell/raw text in the text baseline and preserves table Markdown and vision summaries in the media representation. Previously created knowledge is not rewritten automatically; manually review/re-ingest old content if a strict ablation is needed. Failed jobs can be retried. Content-hash deduplication preserves original uploads. Replacement by same domain/filename invalidates source-managed snippets; there is no connector CDC or automatic retirement of curated Pages.

### Native visual evidence (optional)

The native path embeds original, upright page rasters with ColModernVBERT
(or an explicitly selected ColQwen2 checkpoint). It retains a matrix of
unit-normalized token representations per page, not a single pooled vector.
The SQLite index stores FP16 matrices with model revision, asset hash, shape,
document and page identity. Search uses the average of each query token's
maximum cosine similarity against document tokens (rank-equivalent to
ColBERT's sum of MaxSim scores). Only currently active, scoped source versions
are scored. This exact scan over stored vectors is intended for the bounded
local corpus, not a distributed ANN index.

Text BM25, dense vectors and document/page context produce one page-ranked
stream. A native image stream provides a separate equal RRF vote per physical
page. On a shared page, return its matched element; a pixel-only match returns
an actual full-page evidence anchor with no fabricated text. Prioritize distinct
pages while preserving non-document authority slots and secondary snippets.
Governed Pages still use existing authority resolution. Image-only anchors do
not enter raw, text or media-text indexes. With the optional deployment enabled,
failed layout processing can retain real page images as partial evidence.
The agent's bounded image-inspection tool can read only evidence retrieved in
the current turn, and whole-page image citations require inspection before
structured final output. The visual score itself is not proof of a claim.

## Bundled commerce fixture

The immutable image-built warehouse contains seven synthetic tables: sales, customers, products, fulfillment, refund_events, finance_plan and supplier_terms. Primary keys and documented join grains define the intended relationships; multi-event refunds and monthly plan joins intentionally exercise fan-out. Targets are independent synthetic planning values. Finance-only supplier terms and the contradictory carrier-claim Pages exercise scope and conflict handling. A one-time fixture version installs governed definitions plus three historical SQL-template observations with exact source quotations; these are not live model-generated outputs. Commerce profiles are inserted only for this fixture version and do not overwrite user profiles.

Context lab compares the actual retrieval API in two modes, including authority transfer, graph expansion, conflict metadata and effective vector coverage. Data catalog displays manifest-derived column profiles; it opens the scoped SQL editor rather than bypassing the normal query policy. The commerce check script compares real metrics and joins to SQL reference calculations.

## Deliberate limits

No hosted catalog, live connectors, inherited asset ACLs, SSO/RBAC for the browser, ontology interchange, enterprise lineage, arbitrary generated code or data writes. Snapshot profiles and local owner controls are not live enterprise metadata/governance. Model execution requires configured Gemini; retrieval and manual analysis can operate independently.
