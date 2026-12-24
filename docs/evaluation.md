# Validation and managed-ontology comparison

## Verified local behavior

- 28 automated tests passed (rerun 2026-12-24): scoped retrieval, versions/conflicts, exact vector similarity, feedback, graph expansion, stale embedding protection, DuckDB timeout and AST controls, parameterized metrics, injected Gemini SDK-shaped function responses, geometry, session and chart validation, grounded learning/deduplication, separate text/media indexing, and certified metric provenance persistence and citation binding (injected model/services).
- Real FastEmbed BAAI/bge-small-en-v1.5 model: 384-dimensional vectors, toy relevant-pair cosine 0.854 vs unrelated 0.301. Eight real text/media vectors covered four active demo definitions; current revenue policy ranked first. This is a capability check, not an accuracy benchmark.
- Real API → FastMCP → read-only DuckDB: three regional revenue totals, executed SQL and certified definition.
- Four-process local upload → claim job → CPU Docling/PyMuPDF (two-page digital PDF, cached models, OCR off) → four draft snippets → HTTP crop PNG. Document reached ready.
- TypeScript/Vite build and static serving, CSV snapshot import/profiling, Compose YAML parsing passed.

The local four-process smoke passed again with real MCP/metric/SQL/chart/session isolation, all retrieval modes with real local BGE vectors after indexing (plus explicit lexical fallback before indexing), PDF upload and Docling extraction (two pages, four elements; extended three-page visual fixture, 13 elements including one table and one chart-picture crop), and page/crop PNG. Target-host Docker build/boot and live Gemini were subsequently exercised by the operator: all five retrieval mode checks passed, live learning produced three proposals with repeat-source deduplication, and the selected agent result matched the expected rows. The run failed the certified definition citation assertion. The provenance fix has a passing local regression test; the live chat smoke must be rerun. Cloud embeddings, crop vision and scanned/OCR-only quality remain unverified. Headless Chromium tested the built UI with real local services: metric, chart, context, ontology search, benchmark switching/import, document evidence, page-separated context state and a 390px viewport without horizontal overflow. No Docker daemon or Gemini credentials were available in the development VM; live results above are from the operator’s reported target-host smoke, not an independent VM run.

## Managed Unity Ontology comparison — 2026-12-24

Scope: compare public managed behavior documented by Databricks against the Vhin source, tests and verified local behavior. The baseline is Unity Ontology after its 2026-12-16 rename from Genie Ontology, not the initial OSS branch. Status is functional overlap, not a percentage of code, accuracy, or enterprise readiness.

- **Core**: a small local equivalent of the documented operation exists.
- **Partial**: the underlying concept exists, but important managed behavior is missing.
- **Missing**: no implementation in the current Vhin runtime.
- **Adjacent**: capabilities of other Databricks platform products, not a requirement for a standalone ontology.

| Capability | Managed Unity Ontology | Vhin V2 | Status |
|---|---|---|---|
| Governed concepts | Pages, aliases, domain stewardship, review and publication [1,3,4] | Versioned pages, aliases, draft/certify/reject/deprecate/supersede, validity dates; one trusted owner | Core |
| Domains / taxonomy | Nested domains, governed tags, inherited catalog/schema grouping [4] | Flat domains and explicit dataset links; no tag inheritance or delegated ownership | Partial |
| Learned knowledge | Extracts and maintains snippets from metric views, dashboards, SQL history, Genie assets and supported BI sources [1,2,5] | PDF/image elements become draft snippets; owner-triggered native model extraction from executed SQL and explicit feedback; no continuous SQL/dashboard/notebook mining or semantic model connectors | Partial — critical |
| Source synchronization | Learning updates as assets change; source monitoring [1,2,5] | Job progress, retry, text-hash indexing, source fingerprints and exact normalized learned-definition deduplication; no live refresh, source deletion cascade or fuzzy semantic deduplication | Missing — critical |
| Relevance / authority | OntoRank considers source authority, usage/freshness and governed context [1,2] | BM25 + cosine + RRF + weighted graph diffusion + bounded boosts; no author authority, strict modeled-over-learned precedence, or calibration against managed ranking | Partial |
| Conflict handling | Authority-based resolution; agent may request clarification [1] | Same-domain/same-concept certified-page conflict list; no semantic detection across different concept keys | Partial |
| Certified metrics | Metric views model reusable measures, dimensions, joins, filters, parameters and advanced aggregations [6] | YAML compiler for one base table with a declared expression, dimensions and typed filters; no semantic join planning, window/composable metrics or materialization | Partial |
| Provenance / evidence | Traceable source asset or page, cited knowledge [1,2] | Knowledge/source/evidence IDs, snapshot and SQL, original PDF pages, table/crop geometry; no enterprise catalog lineage or claim-level citation verification | Core (local sources) |
| MCP retrieve/contribute | Five named agent operations, managed user/service-principal access [7] | The same five operation names in real FastMCP; different request/response schemas, limited asset types, local trusted scope | Core (operations only) |
| Feedback loop | Agent reports used/helpful context; surfaced usage and review suggestions [2,3,7] | Workspace feedback deduplicated per turn; positive cited IDs boost rank, correction stored or explicitly extracted into draft; no unattended source learning or autonomous gap proposals | Partial — critical |
| Ontology Manager | Domain/subdomain view, citations/usage/health, knowledge-gap recommendations, source administration [3] | Browse/search/graph/review, ranking and job status; no domain health analytics, contributor rankings or recommendation queue | Partial |
| Source ACLs and stewardship | Catalog-derived permissions, calling identity and delegated roles [1,3,4,7] | Scope filtering before top-K and SQL guards; no identities, role/grant sync or source-level revocation | Missing — production blocker |
| Portability and APIs | Managed authoring API, published support for open format interchange; Ossie described as coming soon in technical announcement [2] | Owner REST and SQLite/YAML; no stable interoperable RDF/OWL/OKF import/export or managed API compatibility | Missing |
| Shared agents | Model-independent governed MCP; knowledge contributed back across agents [2,7] | Local profiles use shared ontology; explicit draft creation and per-session context, Gemini-only built-in chat; external clients trusted inside network | Partial |
| Search / Gateway ecosystem | Unity Search indexes enterprise content; Unity Gateway governs live provider/tool connections [2] | Local ontology search and native Gemini API; no enterprise search connectors, gateway or policy/audit plane | Adjacent |

External-source permission caveat: Databricks documents account-wide visibility of snippets imported from external BI sources such as Power BI, regardless of original source-tool access [5]. Do not describe managed ACL inheritance as universal. Unity Search and Gateway are adjacent services; they are not equivalent to the ontology itself.

### MCP contract check

| Operation | Vhin behavior | Gap |
|---|---|---|
| ontology_search | Single query, trusted scope, mode, draft/history flags, full results and breakdown | Not wire-compatible with managed retrieval protocol; no managed ranking guarantee |
| ontology_get_asset_info | Knowledge item or approved snapshot table, profile/metric metadata | No managed notebooks, dashboards, Genie or general UC asset types |
| ontology_list_domains | Flat list within supplied scope | No identity-derived hierarchical domain discovery/pagination contract |
| ontology_create_page | Explicit draft proposal, owner certification required | No managed authoring workflow/steward grants; changes require manual review |
| ontology_submit_feedback | Per-turn verdict/cited IDs and optional correction | Built-in agent feedback is user/API-driven, with optional correction-to-draft, not automatic native post-answer feedback |

The tool names are 5/5 present. This is not API compatibility, feature coverage, retrieval accuracy, or evidence of parity.

### Priorities for a credible local analogue

1. **Continuous learned knowledge:** selected SQL and correction-to-draft now exist; add unattended source descriptors, version refresh/invalidation, semantic duplicate suggestions and review queues if expanding beyond local scope.
2. **Close the feedback loop:** record retrieval/citation outcomes, surfaced corrections and knowledge gaps; propose source-linked drafts for review without auto-certification.
3. **Improve semantics and authority:** explicit measure/dimension/join/grain model; resolve versioned definitions and cross-concept conflicts; calibrate modeled precedence, relevance, authority and freshness against evaluation.
4. **Evaluate before expanding:** held-out queries, multilingual and visual evidence, correct citations, abstention and scoped retrieval. Add an authenticated policy layer if moving beyond single-owner use. Broad connectors, enterprise gateways and scale are not needed for the local scope.

Databricks announced an initial Unity Catalog OSS ontology branch with model/API, bulk ingestion, MCP and a lightweight manager [2]. It is a distinct baseline; the managed learned-knowledge/ranking implementation is not established by that announcement. No switch to OSS or claim of equivalent managed OntoRank behavior is made here.

## Retrieval development benchmark — 2026-12-24

`evaluation/corpus.json` fixes 25 synthetic knowledge items, 50 questions (including Vietnamese, exact lookup, policy, table, visual and relationship cases), one author-annotated relevant ID per question, 25 out-of-scope hard negatives and a deprecated distractor. The visual descriptions are human-provided synthetic annotations, not OCR/model-generated observations. The runner builds an isolated temporary SQLite context store, executes the real five retrieval modes, and records each ranked ID, effective mode and timing. Keyword strict requires every normalized query term; low recall on natural-language questions is expected. No answer or LLM claims are scored by this fixture.

| Retrieval mode | Recall@5 lexical | Recall@5 BGE | MRR@5 BGE | nDCG@5 BGE | Hit@1 BGE | p95 BGE |
|---|---:|---:|---:|---:|---:|---:|
| Keyword strict | .16 | .16 | .160 | .160 | .16 | 5.62 ms |
| Hybrid text | .84 | .86 | .830 | .838 | .80 | 30.65 ms |
| Multimodal hybrid | 1.00 | 1.00 | .970 | .978 | .94 | 31.27 ms |
| Hybrid authority | .84 | .86 | .830 | .838 | .80 | 32.17 ms |
| Multimodal OntoRank | 1.00 | 1.00 | .970 | .978 | .94 | 31.42 ms |

Measured using the actual FastEmbed BAAI/bge-small-en-v1.5 CPU model, with warm latency including query embedding for non-keyword modes, excluding initial weights download/index. Scope violations: zero in both runs (250 searches each). Visual-only Recall@5: .30 for dense hybrid text, 1.00 for dense multimodal. Graph/authority did not improve aggregate ranking over the matching hybrid mode; the development corpus exposed oversized boosts in the initial implementation, which were corrected before this recorded run. Do not interpret the tuned synthetic results as independent generalization, image recognition quality, or managed parity.

The bundled Evaluation UI reference shows both measured runs; import the full fresh JSON to inspect per-question ranks. Reproduce: `docker compose exec ontology-mcp python evaluation/run.py --dense --output /tmp/evaluation.json`, then `docker compose cp ontology-mcp:/tmp/evaluation.json ./evaluation-run.json`. Omit --dense for lexical-only. Dense mode requires real configured embeddings and fails rather than silently falling back.

## Further evaluation (not measured)

1. Run all five retrieval modes on an independent, larger pre-labelled corpus/query set. Record Recall@k, MRR, nDCG@k, p50/p95 latency, vector coverage and relevance errors; pair English and Vietnamese questions without changing labels.
2. Use held-out metric/policy/follow-up questions with exact result/definition ground truth. Compare base retrieval to graph/authority and report correct answers, valid/actually supportive citations, clarification on conflicts and unsupported-answer rate.
3. Add stale and superseded definitions, out-of-scope distractors and source change tests. Record whether the expected definition appears before alternatives, whether conflicts are surfaced and whether excluded assets leak. Current scope is not authorization.
4. Annotate PDF table and figure regions; measure IoU and extraction/table accuracy first on digital PDFs, then scanned PDFs. Compare media-enriched text retrieval against ordinary text; do not call this image-embedding retrieval.
5. For a head-to-head managed comparison, use the same authorized synthetic corpus and questions, identities, source refresh state and model (where configurable). Report settings, failures, tokens and latency separately. Managed service access and matched tests are not available now.

Demo: boot Compose, execute net revenue by region, inspect SQL/definition, search current/historical policy across modes, upload example PDF and certify a snippet, then test agent result follow-up and disallowed SQL. Use the measured development benchmark for the demo; the independent comparisons in the further evaluation plan remain future work.

## Primary sources

1. [Unity Ontology overview](https://docs.databricks.com/aws/en/unity-ontology/), Databricks documentation.
2. [Introducing Unity Ontology](https://www.databricks.com/blog/introducing-unity-ontology-open-governed-context-layer-enterprise-ai), 2026-12-16.
3. [Ontology Manager](https://docs.databricks.com/aws/en/unity-ontology/ontology-manager/).
4. [Domains and subdomains](https://docs.databricks.com/aws/en/uc-semantics/domains) and [Pages](https://docs.databricks.com/aws/en/uc-semantics/pages).
5. [External knowledge sources](https://docs.databricks.com/aws/en/unity-ontology/external-knowledge-sources).
6. [Unity Catalog metric views](https://docs.databricks.com/aws/en/uc-semantics/metric-views/).
7. [Unity Ontology MCP tools](https://docs.databricks.com/aws/en/agents/mcp-tools/unity-ontology).

Checked 2026-12-24. Public documentation establishes advertised features, not unpublished OntoRank implementation, measured parity, or behavior on the Vhin dataset.
