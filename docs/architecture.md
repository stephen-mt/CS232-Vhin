# Architecture

Vhin processes documents into inspectable evidence and queryable data. The workspace exposes five areas: Documents, Search, Ontology, Data Agent and Evaluation.

![Architecture](../assets/architecture.svg)

## Runtime

| Service | Responsibility |
|---|---|
| API | FastAPI, React workspace, retrieval, ontology, agent and publication |
| Ingestion worker | PDF/image processing, OCR, visual enrichment, classification, schema extraction and Markdown export |
| DuckDB worker | Read-only queries against the base snapshot and published tables |

SQLite stores document metadata, evidence, lexical/vector indexes, classification/extraction runs and sessions. One worker serves queued ingestion, classification and extraction jobs. Batch runs checkpoint and yield after each document, allowing waiting work to proceed. A single large parsing job still occupies the worker until it finishes. Original files, page images, crops, exports and published databases live in persistent volumes. The SQL worker has read-only access to published datasets and no public port.

## Document processing

A user or explicitly authorized agent chooses a processing method. PyMuPDF/Pillow render original page images; Docling handles layout, reading order, OCR and table structure. Optional Gemini enrichment transcribes figures and charts. Unreadable chart values remain null.

Evidence retains source hash, page, normalized bounding box, raw text, Markdown/HTML tables, visual descriptions and image paths. Chart data is stored separately. Partial processing is reported if a page has no extracted regions, a representation exceeds its size limit, or requested visual enrichment is incomplete. Oversized tables are omitted rather than cut into invalid Markdown/HTML. Duplicate source bytes and method reuse the existing job. Reprocessing creates a new generation, even for the same method, with immutable prior evidence. The first successful version becomes active; subsequent versions require explicit activation. Search and default agent retrieval use one active version per source; explicit historical scope remains available for comparisons and citations.

The worker exports Markdown with linked page/crop images and a SHA-256 manifest. Export can be repaired independently of ingestion.

## Retrieval

| Representation | Evidence |
|---|---|
| Text | Extracted text |
| Structure | Text and table Markdown |
| Vision | Text, table Markdown and visual descriptions |
| Native visual | Original page pixels |

Text retrieval supports SQLite FTS/BM25, dense cosine similarity, and reciprocal rank fusion (RRF, k=60). Page-aware search optionally combines region and pooled page ranks. Native visual search uses FP16 multi-vector embeddings and mean MaxSim over page tokens. Indexes retain model identity and native page hashes; missing indexes or models fail explicitly. Coverage reports stored versus eligible evidence for the selected version and representation. Updating missing vectors does not overwrite existing vectors.

These exact-scoring methods target small workloads and reproducible comparisons. Ontology metadata is not used to rerank document results.

## Document intelligence

Classify ready documents using a user-defined taxonomy. Gemini predicts one class or abstains, with an exact source quote. Completed results become searchable document metadata in Ontology, scoped to the same processed source. A failed prediction does not erase an earlier annotation; explicit abstention does. No label changes retrieval scores.

Choose a classified group, define a typed extraction schema, and review and publish selected records. Previous runs supply reusable taxonomies and schemas. Identical source versions and matching model/configuration can reuse prior source-checked results; rejected extraction records are evaluated again. Both workflows checkpoint per document.

Long documents are packed into bounded reading-order evidence batches without splitting evidence regions. Results are merged only when fields agree; conflicting values are rejected, and conflicting type predictions abstain. An oversized region or more than eight batches produces an explicit limit error. This is not arbitrary-length reasoning.

## Structured extraction

Choose ready documents and define a schema. Gemini proposes one record per source, with a literal, quote and evidence ID for each field. Every requested field must be returned; an optional missing field requires an explicit null. The system validates evidence membership, quoted values, types and required fields; unsupported or ambiguous data is rejected. This does not establish semantic correctness. Visual transcriptions require explicit opt-in.

Before reuse or publication, source hashes, quotes, typed values and schema are checked again. Reviewers include/exclude records or correct exact source literals with citations. Corrected data preserves original model fields and does not enter automatic reuse. Existing published tables remain unchanged. Reviewed rows publish to an immutable DuckDB table and a companion field-evidence table. Original data remains unchanged. The warehouse checks the combined snapshot ID, dataset allowlist and document scope before executing SQL.

## Ontology and Data Agent

Ontology connects real datasets, columns, grain, keys, business metrics, documents and user-authored knowledge and source-linked document types. Definitions are bound to an applicable snapshot or evidence source. The original document retrieval remains independent; the managed context extension below adds opt-in learning and authority ranking with scoped one-hop graph support.

The Gemini agent chooses tools for document search, visual inspection, ontology lookup, metric execution and guarded SQL. When enabled, it can inspect staged sources and queue processing. Tool calls, SQL, results and model timings stream to the workspace; final answers retain source citations. These are execution receipts and reference checks, not semantic answer verification. Private model reasoning is not displayed.

Vhin is a local analytical workspace, not a multi-tenant security boundary. Source citations and field validation support verification but do not guarantee answer accuracy.

## Managed ontology branch

The `ontology` branch retains the three-service document workflow. It adds a local, versioned knowledge layer in the API's existing SQLite workspace database. Pages have immutable revisions and an effective published/certified revision; a draft edit does not replace the effective revision. Domains can be declared in YAML or added in the Manager; persisted membership overrides assign or remove existing assets without editing YAML. Domain-scoped search includes subdomains and restricts lexical, dense and graph signals before ranking. Pages have a Markdown body, related assets, version-bound source assets and related Pages (navigation only). Modeled Pages are presented alongside existing concepts, metrics and legacy workspace notes.

Learned snippets retain a source digest, literal quote and document evidence ID, saved SQL receipt or live catalog metadata fingerprint. New and previously auto-activated observations are pending until a reviewer explicitly approves them against a live source. Exact SQL observations use SQL/parameters/snapshot identity rather than execution receipt IDs; alternate receipts are retained. Legacy duplicates remain in history as superseded. Rejected snippets stay rejected. Pages and snippets whose referenced document generation is inactive are excluded from default context; explicit historical document scopes can inspect the older generation. Missing receipts and incompatible snapshots are filtered before context retrieval. Learning is opt-in (`VHIN_ONTOLOGY_AUTO_LEARN=on`) or explicitly authorized per source. It sends bounded text/table, SQL or dataset/metric/concept metadata excerpts plus relevant catalog labels to the configured Gemini model, never query result rows; a valid quote does not establish the semantic correctness of the extracted claim. Automatic learning runs at most five new attempts per 60-second cycle, pauses at 500 pending proposals, alternates active document evidence, recent SQL and catalog metadata, and records failures for explicit retry. Manual learning remains available. Successful exact repeats are reused.

Context search remains independent of document evidence search. BM25 is a lexical baseline. Configurable ranking normalizes seven nonnegative weights over lexical overlap, raw cosine similarity, authority, time-decayed freshness, human feedback, one-hop graph support and observed citation usage. Cosine and lexical coverage gates are independent of the score; weak matches abstain. Graph support is degree-normalized over actual non-containment relationships and cannot admit unrelated candidates. The returned weighted contributions sum to the score; certified Page precedence for an explicit shared domain/concept is a separate ordering constraint. The conflict list denotes possible overlap, not proven contradiction. Ranker weights and thresholds are manually configured, not trained or calibrated. Hybrid uses a separately built content-keyed context embedding index; changes require rebuilding missing vectors. The ranking is Vhin's own implementation, not Databricks' proprietary OntoRank.

The workspace profile is persisted in SQLite and applied to the agent at the start of a turn. Auto mode uses hybrid only when embeddings are configured and complete, otherwise falls back explicitly to authority mode. Before reasoning, the agent retrieves and receives scoped candidate IDs; it must inspect them before citation. Users can override the profile for individual searches. Agent/MCP self-feedback remains telemetry only; explicit local human feedback contributes to ranking. Usage counts validated internal final-answer citation receipts, at most once per session, asset version and UTC day over 90 days. This is a bounded local proxy, not Unity-wide access telemetry. Existing saved six-signal profiles retain zero usage weight. Manual SQL and registered metrics build a structural catalog without loading learned memory. Removing the old hard asset cap and indexing relationship identities prevents the prior lockout on large knowledge sets, though this remains a local exact-scan design, not a distributed vector service.

Source-asset certification records the current content/metadata fingerprint and an audit reason; an asset change invalidates certification. Deprecation remains until explicitly cleared and excludes dependent assets and unavailable source-linked memory from automatic context and agent query execution. Certification of an actual source boosts a reviewed snippet, not an arbitrary related asset. Manual SQL remains available: deprecation is advisory lifecycle policy, not an access-control permission.

Agents can inspect Pages/snippets, record useful context, and optionally create draft Pages. The Manager allows review, publish/certify/archive, history, source learning, search comparison and recent usage. External local agents can connect using the official MCP SDK over stdio; writes are disabled unless the operator opts in. This is still a single-user local workspace: no enterprise governance, source-tool ACL inheritance or managed connector ecosystem.

Design references: [Databricks Unity Ontology](https://docs.databricks.com/aws/en/ontology/), [Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/). This implementation is an independent local subset, not a compatible managed Unity service.
