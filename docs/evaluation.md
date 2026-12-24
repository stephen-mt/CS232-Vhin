# Validation and evaluation

## Tested

- Locked CPU dependencies installed, including Docling, PyMuPDF and FastEmbed. Real BAAI/bge-small-en-v1.5 model downloaded and embedded query/doc texts (384 dimensions): relevant toy-pair cosine 0.854 vs unrelated 0.301; not a benchmark. Indexed eight real text/media vectors for the four active demo definitions; scoped hybrid search returned vector coverage of four and the current net-revenue policy first.
- 23 tests passed in the final suite. SQLite retrieval tests: scope-before-top-K, version review, conflicts, exact cosine with controlled vectors, feedback, graph expansion and stale embedding protection.
- DuckDB tests: actual spawned read-only SQL, CTE, bounded result, timeout, external function denial, parameterized certified metrics.
- Native Gemini function-loop tests use SDK-shaped injected responses, not live inference. Session isolation and normalized geometry tested.
- Real local API → FastMCP Streamable HTTP → DuckDB worker returned three regional revenue totals, SQL and the certified definition.
- Real four-process local integration: API multipart upload → job claim → CPU Docling/PyMuPDF conversion of a two-page digital PDF (cached models, OCR off) → four persisted draft snippets and positioned elements including table crop/HTML/Markdown → HTTP PNG delivery. The document reached ready.
- TypeScript/Vite production build passed; the API served the built HTML. Offline CSV snapshot import and manifest profiling passed. Compose YAML parsed. No Docker daemon was available for a full container build; Chromium executable was missing for browser smoke.

## Not yet verified

Live Gemini chat, cloud embeddings, vision and OCR-only/scanned document quality require credentials or model assets. Full Compose boot on the target laptop, interactive browser test and real multimodal benchmarks remain host validation tasks. No claim of equivalent managed Unity Ontology accuracy or feature coverage is made.

## Reproducible demo

1. Launch Compose, check /api/health, run net revenue by region and inspect SQL/results.
2. Search net revenue across retrieval modes; certified v2 is preferred, v1 appears only when historical knowledge is requested. Inspect graph and scores.
3. Upload the example PDF; inspect table crop and page bounding box, certify a relevant snippet, index embeddings if configured.
4. Ask the configured agent for revenue by region, follow up on that result, and ask a policy question. Inspect tool activity and citation links. Try a disallowed dataset or SQL function.

For evaluation, label relevance judgments in advance and compare Recall@k, MRR, nDCG@k, latency, conflict surfacing and citation correctness by mode. Evaluate question-to-result correctness on held-out questions and bounding-box IoU on annotated pages. Report provider failures separately. Do not claim numerical quality metrics without measured benchmarks.
