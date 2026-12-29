# Validation and managed-ontology comparison

## Verified local behavior

- 39 automated tests passed (commerce revision, 2026-12-24): scoped retrieval, versions/conflicts, exact vector similarity, feedback, graph expansion, stale embedding protection, DuckDB timeout and AST controls, parameterized metrics, injected Gemini SDK-shaped function responses, geometry, session and chart validation, grounded learning/deduplication, separate text/media indexing, certified metric provenance binding, learned-snippet lifecycle, source-version invalidation, bounded SQL learning, authority precedence, usage telemetry, and scoped external MCP (model calls injected where credentials are required).
- Real FastEmbed BAAI/bge-small-en-v1.5 model: 384-dimensional vectors, toy relevant-pair cosine 0.854 vs unrelated 0.301. Eight real text/media vectors covered four active demo definitions; current revenue policy ranked first. This is a capability check, not an accuracy benchmark.
- Real API → FastMCP → read-only DuckDB: three regional revenue totals, executed SQL and certified definition.
- Four-process local upload → claim job → CPU Docling/PyMuPDF (two-page digital PDF, cached models, OCR off) → four draft snippets (previous revision) → HTTP crop PNG. Document reached ready.
- TypeScript/Vite build and static serving, CSV snapshot import/profiling, Compose YAML parsing passed.

The earlier four-process smoke passed real BGE indexing, real PDF ingestion (including a table and chart crop), and page/crop PNG retrieval. The operator subsequently built and ran the earlier revision in Docker on the target host. Live Gemini chat passed the expected result and certified citation ID after the provenance fix; live manual learning returned three proposals and deduplicated repeated sources. The operator also demonstrated PDF text, table and vision-enriched chart answers with linked visual evidence, reporting processing below 20 seconds for those examples. This is a small demo, not a controlled latency or semantic-answer benchmark.

For M4, the development VM ran the real API, FastMCP and DuckDB services: base smoke passed, and the lexical 50-question benchmark retained the Recall@5 values below with zero scope violations. Chromium tested the built UI against these services: analyst metric/chart, steward snippet promotion and certification, administrator evaluation, and 390px layout. The browser's document fixture was seeded with extracted evidence; real new-document ingestion, dense ranking and live Gemini on M4 still require a target-host rerun. The VM has no Docker daemon or Gemini credentials. Scanned/OCR-only quality and cloud embeddings remain unverified.

## Commerce snapshot validation — 2026-12-24

The test fixture uses actual deterministic synthetic relational data: 24,000 sales, 2,500 customers, 240 products, 14,336 fulfillment rows, 2,232 refund events, 105 plan rows and 240 supplier terms. This is independently generated example data, not an official public benchmark or customer data. The historical observations, source quotes and conflicts are explicit fixtures. The 8-case test uses the running local API → MCP → DuckDB; no agent answer is synthesized and no Gemini credentials are required.

| Check | Measured development result |
|---|---|
| Authority retrieval | Query “parcel success ratio”: observed legacy snippet ranked first in ungoverned lexical-media retrieval; current certified Page ranked first after governance and inherited concept relevance |
| Certified conflict | Both carrier claim deadline Pages surfaced |
| Scope | Restricted supplier Page absent for Commerce, present for Finance; direct SQL refused for Commerce |
| Graph | OTD retrieved current Page; governed mode also returned shipment grain and lost-rate neighbors |
| On-time delivery | Certified delivered-only 67.13%; legacy all-shipment denominator 66.24% |
| Refund join | Naive 6,790,086,000 VND; correct distinct-order grain 5,088,522,000 VND (+33.44% naive overstatement) |
| Monthly plan | Naive target sum 14,426,634,352,350 VND; correct month-region sum 70,659,376,650 VND |
| Completion | 8/8 API checks passed; ordinary smoke also passed |

Reproduce with `python3 scripts/demo_eval.py --output commerce-validation.json`. The browser's Commerce validation view includes the measured reference and supports importing a fresh run. Reported snapshots and API timings are run-specific. The same fixture may produce different retrieval ranks when dense embeddings or manually changed knowledge are present. Chromium tested the current UI against real services (scoped catalog, SQL preview, live ranking comparison, conflicting Pages, focused graph, concept promotion controls, Commerce validation and 390px layout). The current revision's 50-question lexical ablation passed with unchanged Recall@5 and zero scope violations. Its dense BGE reference remains historical; target-host Docker/Gemini and dense validation must be rerun.

## Managed Unity Ontology comparison — 2026-12-24

Scope: compare public managed behavior documented by Databricks against the Vhin source, tests and verified local behavior. The baseline is Unity Ontology after its 2026-12-16 rename from Genie Ontology, not the initial OSS branch. Status is functional overlap, not a percentage of code, accuracy, or enterprise readiness.

- **Core**: a small local equivalent of the documented operation exists.
- **Partial**: the underlying concept exists, but important managed behavior is missing.
- **Missing**: no implementation in the current Vhin runtime.
- **Adjacent**: capabilities of other Databricks platform products, not a requirement for a standalone ontology.

| Capability | Managed Unity Ontology | Vhin commerce | Status |
|---|---|---|---|
| Governed concepts | Pages, aliases, domain stewardship, review and publication [1,3,4] | Versioned pages, aliases, draft/certify/reject/deprecate/supersede, validity dates; one trusted owner | Core |
| Domains / taxonomy | Nested domains, governed tags, inherited catalog/schema grouping [4] | Nested domains, explicit dataset links; no inherited permissions or delegated ownership | Partial |
| Learned knowledge | Extracts and maintains snippets from metric views, dashboards, SQL history, Genie assets and supported BI sources [1,2,5] | PDF/image evidence becomes active learned snippets; opt-in asynchronous learning from executed raw SQL, explicit corrections and manual draft creation; no dashboard/notebook mining or semantic model connectors | Partial — critical |
| Source synchronization | Learning updates as assets change; source monitoring [1,2,5] | Job progress, retry, text-hash indexing, source fingerprints, exact normalized deduplication; source revision retirement for automatically learned document snippets and snapshot invalidation for SQL; no connector polling, source deletion cascade or fuzzy deduplication | Partial |
| Relevance / authority | OntoRank considers source authority, usage/freshness and governed context [1,2] | BM25 + cosine + RRF + weighted graph diffusion + bounded usage/feedback boosts; certified Page precedence for matching concepts in authority modes; no author authority or calibration against managed ranking | Partial |
| Conflict handling | Authority-based resolution; agent may request clarification [1] | Same-domain/same-concept certified-page conflict list; no semantic detection across different concept keys | Partial |
| Certified metrics | Metric views model reusable measures, dimensions, joins, filters, parameters and advanced aggregations [6] | YAML compiler for one base table with a declared expression, dimensions and typed filters; no semantic join planning, window/composable metrics or materialization | Partial |
| Provenance / evidence | Traceable source asset or page, cited knowledge [1,2] | Knowledge/source/evidence IDs, snapshot and SQL, original PDF pages, table/crop geometry; no enterprise catalog lineage or claim-level citation verification | Core (local sources) |
| MCP retrieve/contribute | Five named agent operations, managed user/service-principal access [7] | The five operation names in real FastMCP, optional digest-based bearer clients with fixed profile scope and write grants; different schemas and limited asset types | Core (operations only) |
| Feedback loop | Agent reports used/helpful context; surfaced usage and review suggestions [2,3,7] | Per-turn feedback, retrieval and cited-use events; bounded citation/feedback boosts, corrections to draft, opt-in SQL learning queue; no autonomous semantic gap proposals | Partial |
| Ontology Manager | Domain/subdomain view, citations/usage/health, knowledge-gap recommendations, source administration [3] | Dedicated steward view with hierarchy, live domain use, top cited items, learned snippets, review and source queue; no contributor rankings or semantic gap recommendations | Partial |
| Source ACLs and stewardship | Catalog-derived permissions, calling identity and delegated roles [1,3,4,7] | Scope filtering before top-K and SQL guards; configured MCP principals only, browser workspace views are not authentication; no catalog ACL sync or source-level revocation | Missing — production blocker |
| Portability and APIs | Managed authoring API, published support for open format interchange; Ossie described as coming soon in technical announcement [2] | Owner REST and SQLite/YAML; no stable interoperable RDF/OWL/OKF import/export or managed API compatibility | Missing |
| Shared agents | Model-independent governed MCP; knowledge contributed back across agents [2,7] | Local profiles share ontology, per-session context and optional scoped MCP endpoint for external clients; native chat is Gemini-only | Partial |
| Search / Gateway ecosystem | Unity Search indexes enterprise content; Unity Gateway governs live provider/tool connections [2] | Local ontology search and native Gemini API; no enterprise search connectors, gateway or policy/audit plane | Adjacent |

External-source permission caveat: Databricks documents account-wide visibility of snippets imported from external BI sources such as Power BI, regardless of original source-tool access [5]. Do not describe managed ACL inheritance as universal. Unity Search and Gateway are adjacent services; they are not equivalent to the ontology itself.

### MCP contract check

| Operation | Vhin behavior | Gap |
|---|---|---|
| ontology_search | Single query, trusted scope, mode, draft/history flags, full results and breakdown | Not wire-compatible with managed retrieval protocol; no managed ranking guarantee |
| ontology_get_asset_info | Knowledge item or approved snapshot table, profile/metric metadata | No managed notebooks, dashboards, Genie or general UC asset types |
| ontology_list_domains | List within fixed client scope, with parent IDs | No managed hierarchical discovery/pagination contract |
| ontology_create_page | Explicit draft proposal, owner certification required | No managed authoring workflow/steward grants; changes require manual review |
| ontology_submit_feedback | Per-turn verdict/cited IDs and optional correction | Built-in agent feedback is user/API-driven, with optional correction-to-draft, not automatic native post-answer feedback |

The tool names are 5/5 present. This is not API compatibility, feature coverage, retrieval accuracy, or evidence of parity.

### Priorities for a credible local analogue

1. **Continuous learning:** extend local source-version lifecycle to dashboard, BI and notebook connectors, explicit deletion/revocation, and semantic duplicate suggestions.
2. **Feedback loop:** evaluate actual support for claims; surface knowledge gaps and steward recommendations, not just empty-search counts.
3. **Semantics and authority:** extend measure/dimension/join/grain model; resolve cross-concept conflicts and calibrate relevance, authority and freshness on held-out queries.
4. **Production access:** validate identity-derived catalog grants, source ACL revocation and audit; current browser roles are local navigation only.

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

The BGE columns are reference measurements from the prior revision; the commerce revision reran lexical only. The dense reference was measured using the actual FastEmbed BAAI/bge-small-en-v1.5 CPU model, with warm latency including query embedding for non-keyword modes, excluding initial weights download/index. Scope violations: zero in both runs (250 searches each). Visual-only Recall@5: .30 for dense hybrid text, 1.00 for dense multimodal. Graph/authority did not improve aggregate ranking over the matching hybrid mode; the development corpus exposed oversized boosts in the initial implementation, which were corrected before this recorded run. Do not interpret the tuned synthetic results as independent generalization, image recognition quality, or managed parity.

The bundled Evaluation UI reference shows both measured runs; import the full fresh JSON to inspect per-question ranks. Reproduce: `docker compose exec ontology-mcp python evaluation/run.py --dense --output /tmp/evaluation.json`, then `docker compose cp ontology-mcp:/tmp/evaluation.json ./evaluation-run.json`. Omit --dense for lexical-only. Dense mode requires real configured embeddings and fails rather than silently falling back.

## Release verification — 2026-12-28

The final service-level release check used a fresh synthetic snapshot and real HTTP/MCP and DuckDB services, without a cloud model or dense provider. Commerce validation passed 8/8 checks, including authority resolution, conflicts, graph expansion, scoped query denial and join-grain correctness. The 50-question benchmark was rerun across all five modes (250 searches): zero scope violations, Recall@5 of 0.16 / 0.84 / 1.00 / 0.84 / 1.00 respectively, matching the previous lexical run. Median retrieval latency was 3.7–4.4 ms in this environment. Dense reference results above remain prior measurements. These checks do not validate a live model, fresh vision enrichment or production authorization.

## Further evaluation (not measured)

1. Run all five retrieval modes on an independent, larger pre-labelled corpus/query set. Record Recall@k, MRR, nDCG@k, p50/p95 latency, vector coverage and relevance errors; pair English and Vietnamese questions without changing labels.
2. Use held-out metric/policy/follow-up questions with exact result/definition ground truth. Compare base retrieval to graph/authority and report correct answers, valid/actually supportive citations, clarification on conflicts and unsupported-answer rate.
3. Add stale and superseded definitions, out-of-scope distractors and source change tests. Record whether the expected definition appears before alternatives, whether conflicts are surfaced and whether excluded assets leak. Current scope is not authorization.
4. Annotate PDF table and figure regions; measure IoU and extraction/table accuracy first on digital PDFs, then scanned PDFs. Compare media-enriched text retrieval against ordinary text; do not call this image-embedding retrieval.
5. For a head-to-head managed comparison, use the same authorized synthetic corpus and questions, identities, source refresh state and model (where configurable). Report settings, failures, tokens and latency separately. Managed service access and matched tests are not available now.

Demo: boot Compose, execute net revenue by region, inspect SQL/definition, search current/historical policy across modes, upload example PDF, promote a learned snippet to a Page and certify the Page, then test agent result follow-up and disallowed SQL. Use the measured development benchmark for the demo; the independent comparisons in the further evaluation plan remain future work.

## Primary sources

1. [Unity Ontology overview](https://docs.databricks.com/aws/en/unity-ontology/), Databricks documentation.
2. [Introducing Unity Ontology](https://www.databricks.com/blog/introducing-unity-ontology-open-governed-context-layer-enterprise-ai), 2026-12-16.
3. [Ontology Manager](https://docs.databricks.com/aws/en/unity-ontology/ontology-manager/).
4. [Domains and subdomains](https://docs.databricks.com/aws/en/uc-semantics/domains) and [Pages](https://docs.databricks.com/aws/en/uc-semantics/pages).
5. [External knowledge sources](https://docs.databricks.com/aws/en/unity-ontology/external-knowledge-sources).
6. [Unity Catalog metric views](https://docs.databricks.com/aws/en/uc-semantics/metric-views/).
7. [Unity Ontology MCP tools](https://docs.databricks.com/aws/en/agents/mcp-tools/unity-ontology).

Checked 2026-12-24. Public documentation establishes advertised features, not unpublished OntoRank implementation, measured parity, or behavior on the Vhin dataset.

## Independent financial report retrieval — TAT-QA

Frozen upstream [TAT-QA test gold](https://github.com/NExTplusplus/TAT-QA) (CC BY 4.0), Git commit and blob pinned in `evaluation/tatqa_manifest.json`. Select the first 80 table UIDs in lexical order before running, with all 481 associated questions (209 table, 152 table/text, 120 text). Corpus: 80 parsed tables and 408 paragraphs, globally searched across unrelated reports. No query-specific document filter, gold labels, answer text fields, derivations, generated clues, curated concepts or benchmark-specific ranking modifications. Gold cell/paragraph mappings are used only by the scorer. The source provides parsed content, not page images; this does **not** evaluate OCR, vision enrichment, or native multimodal embeddings. A table's body is flat cell text; the media index also receives its Markdown structure.

Baseline on 2026-12-28, actual `ContextStore.search` on all 481 queries and all five modes; no provider or vectors. Results are not official TAT-QA answer EM/F1 and retrieval across all contexts is a different task from answering with the given context.

| Requested mode | Actual mode | Recall@5 | MRR@5 | nDCG@5 | All evidence@5 | Zero hit@5 |
|---|---|---:|---:|---:|---:|---:|
| keyword_strict | keyword_strict | 0.42% | 0.31% | 0.34% | 0.42% | 99.58% |
| hybrid_text | lexical_text | 77.86% | 62.25% | 66.15% | 77.75% | 22.04% |
| multimodal_hybrid | lexical_media | 79.31% | 64.28% | 68.03% | 79.21% | 20.58% |
| hybrid_authority | lexical_text_authority | 77.86% | 62.25% | 66.15% | 77.75% | 22.04% |
| multimodal_ontorank | lexical_media_authority | 79.31% | 64.28% | 68.03% | 79.21% | 20.58% |

The final mode's Recall@5 by source: table 75.60%, table+text 75.00%, text 91.25%. Identical authority-mode outcomes are expected here: imported observations have no certified ontology graph, feedback or usage. This benchmark does not establish an OntoRank advantage. Report includes every incomplete final-mode retrieval in [the frozen result](../evaluation/tatqa_lexical_result.json); the local runner retains every question/mode, rank, gold ID and latency. Strict keyword AND matching is an intentionally poor baseline for natural questions, not production default. No benchmark-driven optimization was conducted. This run is lexical only; dense/agent runs are separately reported below. Vision/OCR is out of scope for this parsed-data dataset.

### Reproduce

Download the exact licensed source outside the repository:

    mkdir -p data
    curl -fL https://raw.githubusercontent.com/NExTplusplus/TAT-QA/870accc41953dcde885aabeb963d94aabdc0fbc3/dataset_raw/tatqa_dataset_test_gold.json -o data/tatqa.json
    docker compose cp data/tatqa.json ontology-mcp:/tmp/tatqa.json
    docker compose exec ontology-mcp python evaluation/tatqa.py --input /tmp/tatqa.json --output /tmp/tatqa-lexical.json
    docker compose cp ontology-mcp:/tmp/tatqa-lexical.json data/tatqa-lexical.json

The full source Git blob is verified before selection. Add `--dense` for a real configured embedding model; errors abort, not fall back. All run data is local and ignored by Git.

### Live agent on an isolated workspace

Do not populate your normal ontology. Stop the normal stack (preserving volumes); use a separate Compose project with new volumes. The agent sees only the imported snippets and table Markdown in new sessions. The commands below perform a lexical live-agent run. For dense, add `--dense` to preparation and omit `EMBEDDING_PROVIDER=off` when starting; keep auto indexing/learning off. This requires the real configured model weights. Use a valid Gemini configuration in your local ignored `.env`.

    docker compose down
    docker compose -p vhin-tatqa run --rm --no-deps -v "$PWD/data/tatqa.json:/tmp/tatqa.json:ro" ontology-mcp python evaluation/tatqa.py --input /tmp/tatqa.json --prepare /data/ontology/ontology.db
    env EMBEDDING_PROVIDER=off VHIN_AUTO_INDEX=off VHIN_AUTO_LEARN=off docker compose -p vhin-tatqa up -d
    docker compose -p vhin-tatqa cp data/tatqa.json ontology-mcp:/tmp/tatqa.json
    docker compose -p vhin-tatqa exec ontology-mcp python evaluation/tatqa.py --input /tmp/tatqa.json --agent-url http://api:8000 --agent-limit 20 --output /tmp/tatqa-agent.json
    docker compose -p vhin-tatqa cp ontology-mcp:/tmp/tatqa-agent.json data/tatqa-agent.json
    docker compose -p vhin-tatqa down
    docker compose up -d

The live runner uses the existing API and MCP agent (no mocked tools). It refuses an ontology containing any other domain. The 20-question default is a fixed UID-ordered subset, not success-selected; set `--agent-limit 481` for the complete set if quota permits. It records errors, answers, golds, retrieved/cited IDs, grounding, timing and a conservative exact-answer diagnostic limited to strict span or single-number matching; this is not official answer EM/F1 or semantic accuracy. Errors are in the denominator. Inspect raw answers independently against the gold and evidence. No feedback or automatic learning is injected; Vhin's normal citation-usage telemetry remains enabled and may influence later queries in this sequential live run. Avoid feeding gold or failed examples back into the system; use a separate development set if tuning later. The separate project's volumes remain after `down`; use a new project name for a fresh run.

### Real Gemini pilot — 2026-12-28

Ran the frozen first 20 question UIDs against an isolated ontology, actual API, native Gemini function calling, MCP and warehouse process. Model: `gemini-3.5-flash-lite`, lexical media/authority retrieval (embeddings off), no automatic learning. No retries or success-only filtering.

| Result | Count / 20 |
|---|---:|
| Answer returned | 8 |
| Turn error | 12 |
| All gold evidence cited | 5 |
| Strict exact-answer diagnostic | 0 |
| Post-run qualitative content match | 6 |
| Content match AND all mapped gold evidence cited | 5 |

12 HTTP 429 responses were observed in provider logs; they are retained as failures. The strict automatic score rejects multi-number explanatory answers, including correct calculations, so it is **not** an accuracy estimate. The separately labeled, non-blinded qualitative review found six answers matching the gold content (including a correct answer without citations). Two returned answers used unrelated reports: financial questions without a company identifier are genuinely ambiguous when searching a global corpus. Five matched both content and mapped source; this does not prove all claims of the prose were entailed. See [all 20 raw results and tool traces](../evaluation/tatqa_agent_pilot.json). No system tuning, prompt changes, or gold feedback followed this run. Provider quota and global document ambiguity are demonstrated failure modes, not hidden behind a smoke-test PASS.

### Dense retrieval — same frozen 481 questions

After verifying that the downloaded full-source Git blob exactly matches the pinned SHA and that its selected records equal the earlier lexical input, ran the same untouched retrieval stack with actual FastEmbed `BAAI/bge-small-en-v1.5` (384 dimensions). Text and media embeddings were both built with real model weights; no lexical-only substitution occurred.

| Mode | Recall@5 | MRR@5 | nDCG@5 | All evidence@5 | Zero hit@5 | p95 latency (ms) |
|---|---:|---:|---:|---:|---:|---:|
| keyword_strict | 0.42% | 0.31% | 0.34% | 0.42% | 99.58% | 58.14 |
| hybrid_text | 82.02% | 63.72% | 68.31% | 81.91% | 17.88% | 122.08 |
| multimodal_hybrid | 83.26% | 65.23% | 69.73% | 83.16% | 16.63% | 121.77 |
| hybrid_authority | 82.02% | 63.72% | 68.31% | 81.91% | 17.88% | 137.18 |
| multimodal_ontorank | 83.26% | 65.23% | 69.73% | 83.16% | 16.63% | 140.81 |

Final mode Recall@5: table 81.34%, table+text 78.29%, text 92.92%. Of 481 questions, 400 had all mapped evidence in top five, 80 had no evidence hit, and one had only partial evidence. Incomplete ranks retained in [the dense report](../evaluation/tatqa_dense_result.json). Dense media improved Recall@5 by 3.95 percentage points over its lexical counterpart; table structure plus dense improved by 1.24 points versus dense text. These are observed within this fixed corpus, not statistical significance or claims about the managed product. The live Gemini pilot above was lexical, not dense; combining these results does not establish a dense live-agent answer score.

## Multimedia document evaluation

The MMLongBench-Doc evaluation is separate from TAT-QA: it starts from original PDFs rather than pre-extracted tables and paragraphs. The frozen subset has **37 questions, 4 whole PDFs, 75 pages**; 11 questions refer to multiple pages. Text, table, chart, figure and layout groups overlap (10, 9, 8, 7 and 8 questions respectively). Source: [MMLongBench-Doc](https://github.com/mayubo2333/MMLongBench-Doc), research dataset CC BY-NC 4.0. The manifest pins the revision, sample hash, document hashes and question indices, and was committed before extraction. It is a deliberately small modality-coverage subset, not an estimate of the full benchmark.

### Experimental design

| Condition | Input to the same retrieval algorithm |
|---|---|
| A | Raw extracted text (including flattened table cells) |
| B | A + table Markdown |
| C | A + actual vision-generated summaries |
| D | A + table Markdown + actual vision-generated summaries |

All four use the same documents, evidence elements, titles, stable candidate IDs, query and scope. No reference answers, page labels, hand-annotated regions or benchmark-specific rules enter the index. A picture with no raw text remains a metadata-only candidate in every condition. This deliberate control differs from the production index, which can omit empty unenriched pictures. D + OntoRank uses the same representation and is a separate ranking comparison; the bare PDF collection has no certified business mapping, feedback or authority history. Do not infer managed ontology performance from that comparison.

The runner uses the production Docling/OCR extraction worker and actual ContextStore search. It checks SHA-256 on every upstream input. All 37 questions remain in results even when a document fails extraction. Metrics:
- Page Recall@5: fraction of reference document/page pairs found in the first five returned evidence elements; duplicate elements from one page count once.
- All pages@5, Hit@1 and MRR@5; modality-specific and multi-page breakdowns.
- Extraction coverage, valid geometry, matching crop pixels and actual vision enrichment. Geometry/pixel checks do not prove semantic extraction.
- Six hand-inspected source regions with approximate bounding boxes (IoU ≥ 0.5), literal label preservation and same-row cell co-occurrence. These are small diagnostic probes, not official bounding-box annotations or a full extraction accuracy benchmark.
- Search latency excludes ingestion, indexing and query-vector generation.

### Reproduce

Use a fresh local directory. From the repository root with uv, the normal `.env` supplies the configured embedding and optional Gemini vision provider. Prefer a real local BGE embedding model; set `VHIN_OCR=on`. The evaluator downloads the public PDFs/annotations into the ignored `data/` directory and validates their hashes. Do not use private documents. Inspect provider data processing terms before enabling vision.

```bash
uv run --locked --extra ingest --extra local-embedding --env-file .env \
  python evaluation/multimedia.py --download \
  --input-dir data/multimedia/input \
  --work-dir data/multimedia/run-01 \
  --output data/multimedia/result.json
```

Use `--download-only --input-dir data/multimedia/input` to acquire and verify inputs separately, then omit `--download` for evaluation. For an offline text/table run use `--no-vision` and prefetch the local Docling/OCR and BGE weights before restricting network access.

Run with `--lexical` only if intentionally measuring lexical-only retrieval. It is never an automatic dense fallback. If no vision summaries are produced, C, D and D + OntoRank are reported **not run**, not zero or simulated. If some visual regions were enriched, they are retained alongside unenriched regions; inspect vision coverage before interpreting the result. The initial run used a 12-region cap per document. The revised worker defaults to all detected visual regions, batching same-page crops with the page raster and bounded retries/time budget. Figures missed by Docling may be recovered from actual PDF raster placements. Unenriched regions and their reasons remain explicit. Use a new work directory for every extraction run; `--reuse-extraction` permits reranking existing, hash-checked extraction outputs without another provider call. Model installation may be slow on CPU. The local inference path disables ONNX and Hugging Face telemetry; if network telemetry remains a concern, apply your own outbound egress controls during local recognition.

Alternatively, use the isolated evaluation image (Docker, fish shell):

```fish
mkdir -p data/multimedia
docker build --target multimedia-eval -t vhin-multimedia-eval .
docker run --rm --user (id -u):(id -g) --env-file .env \
  -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --download --input-dir /work/input --work-dir /work/run-01 \
  --output /work/result.json
```

The optional target is not part of `docker compose up`. For a text/table-only run add `--no-vision`. The input, extracted artifacts and caches remain in the bind mount. No secrets are baked into the image. On this VM the Docker target has not been built because Docker is unavailable.

Open Vhin as **AI administrator → Evaluation → Multimedia → Import run**, choose `data/multimedia/result.json`. The UI shows only measured values, extraction/region diagnostics and all per-question ranking failures. It leaves unmeasured conditions blank.

**Initial measured reference:** user local Docker, 2026-12-28. All 75 pages were represented by 1,127 elements; 45 of 96 visual regions were enriched (48 attempted). Page Recall@5 was 57.84% for A/B, 60.54% for C/D/D + OntoRank. Chart recall increased from 37.50% to 62.50%, figure recall decreased from 35.71% to 21.43%. The result is archived in `evaluation/multimedia_baseline.json`; the original report is retained by the operator. It measures page evidence retrieval, not answer accuracy. TAT-QA remains a parsed-document robustness benchmark.

### Revised extraction and ranking: paired comparison

The revised worker uses explicit nearby caption links, actual embedded-image placements, and batch vision with original page context. It never changes a bounding box using gold labels or model predictions. Defaults: `VHIN_VISION_BATCH_SIZE=4`, `VHIN_VISION_MAX_REGIONS=0` (no fixed region count cap), `VHIN_VISION_TIME_BUDGET=480` seconds per document. Transient errors are retried with bounded backoff; exhausted 429 responses stop further requests and preserve partial output. Inference image compression does not alter saved evidence. A new run may have a different candidate count from the original extraction; do not attribute that combined difference to ranking alone.

For physical document snippets, the search engine builds scoped lexical document/page representations, max-pools compatible element similarity to pages and documents, fuses the ranked page leaders with the element BM25/vector streams, then softly discounts repeated evidence from the same page. Document relevance is a bounded prior, never a hard document filter. Curated definitions and authority/graph-only result positions are preserved. Parsed TAT-QA entries without physical page geometry keep the original path. No query routing or benchmark-specific parameters were added.

The evaluator now runs the revised ranker and the old element-only ranker on the **same** populated store, embeddings, scope, questions and representation for A–D and D + OntoRank. It measures both even if the new ranker performs worse. The published initial run remains distinct from the paired legacy score. Run once with the original cached extraction to isolate ranker effects (no new vision request):

```fish
docker run --rm --user (id -u):(id -g) --env-file .env \
  -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --input-dir /work/input --work-dir /work/run-01 \
  --reuse-extraction --output /work/ranking-comparison.json
```

Then run a separate fresh extraction (`/work/run-02`, output `/work/result-v2.json`) to assess the revised complete pipeline. The same frozen manifest and questions are used; no change to the scoring. When sharing only cached extraction JSONs, `--reuse-extraction --metadata-only` permits ranking while explicitly marking pixel verification unavailable. Never use cached metadata as proof of successful extraction or crop integrity.

The revised pipeline has unit/functional coverage and the UI supports both current and earlier report formats. Full vision extraction and retrieval must be measured on the operator's machine; no newer performance number is asserted until the independent runs complete.


## Native pixel retrieval and fusion

This is a separate, stronger representation, not additional gold labeling.
Use the **same frozen source PDFs and 37 questions**. The native-only run
renders all original pages (including any without OCR elements) and calls the
real local visual encoder. It does not invoke Docling, Gemini, or a text
embedding provider. The optional paired run reuses existing extraction and
measures:

- **Pixels:** independent whole-page ColModernVBERT retrieval, MaxSim.
- **Text:** current page-aware text/table/summary ranker (D when real vision
  summaries exist; otherwise B).
- **Fusion:** equal RRF votes from text-page and visual-page ranks with
  distinct-page preference; uses the same archive and questions.

The index cache is shared by source-image digest and exact model revision,
and stored under `data/multimedia/cache/native-vectors` in the evaluation image.
A full native result requires all 75 pages indexed; missing weights and
inference failures produce a nonzero exit with an explicit not-run report.
Neither scores nor a text fallback are substituted. Source rendering and
indexing time are separate from p50 query+search latency. Pixel results cite
whole pages, not purportedly exact regions. The previous A–D protocol and
initial results remain intact. Model pretraining contamination has not
been independently audited.

### Run without any model API key

```fish
docker build --target multimedia-eval -t vhin-multimedia-eval .
docker run --rm --user (id -u):(id -g) \
  -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --input-dir /work/input --work-dir /work/native-01 \
  --native-only --output /work/native-result.json
```

Add `--download` if the frozen input is not already cached. The checkpoint is
downloaded on first use. If the default checkpoint is unavailable and the
host has sufficient RAM, explicitly choose
`-e VHIN_VISUAL_MODEL=vidore/colqwen2-v1.0-hf` before the image name; report
and cache identify the selected model/revision. This alternative is larger
and has not been tested here. Never compare its result as if it came from
the default model.

### Compare against an existing extraction

```fish
docker run --rm --user (id -u):(id -g) --env-file .env \
  -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --input-dir /work/input --work-dir /work/run-01 \
  --reuse-extraction --native-visual --output /work/native-fusion.json
```

Use the directory containing the extraction you want to compare (e.g.
`run-02`). Both native and fusion runs can be imported in **AI administrator
→ Evaluation → Multimedia**. Source page rendering was verified for all four
PDFs (75 pages), and code-level tests exercise ranking, scope, retirement,
asset integrity, and image transport with controlled fixtures. Actual native
checkpoint weights could not be fetched in the development environment; no
native benchmark score is asserted.
