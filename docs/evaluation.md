# Demo and evaluation

## Demonstration

1. In **Agents**, create a role with a business description, finance domain and
   approved orders dataset. It registers dynamically through Omnigent.
2. In **Analyze**, ask a business question, inspect the recorded ontology and
   SQL calls, cite the executed result and ask a follow-up in the same session.
3. Ask for a comparison as a chart; inspect the actual tool-generated chart and
   its SQL result through Activity. Try a question requiring an unapproved table:
   the model should clarify or abstain; the tool refuses unauthorized access.
4. In **Knowledge**, import CSV/Parquet, upload a text-based PDF, review extracted
   text/tables and publish linked snippets. Ask a question about the new business
   rule and verify the original page citation. Reopen after restart.

## Evidence so far

| Check | Status |
| --- | --- |
| Native Unity retrieval, pages, domains, permissions and links | Live tested |
| Omnigent profile registration, session persistence | Live tested |
| DuckDB SQL / approved result IDs, external files and writes denied | Live tested |
| CSV/Parquet upload; Docling two-page text/table PDF and native snippet sync | Live tested |
| Human-confirmed draft/publication, restart persistence | Live tested |
| Local Qwen3 tool calls via Responses and Chat Completions | Live endpoint tested |
| Codex sandbox / Omnigent openai-agents integrated turn | Blocked by development VM isolation (kernel sandbox / Unix socket) |
| Compose config, React production build | Validated; actual Docker run/browser interaction pending |
| SQL-to-chart creation and cross-profile denial | Real MCP call, retrieved persisted chart, wrong-profile result refused |
| Model-generated chart | Integrated model decision pending |

See [deployment](deployment.md) for acceptance. Do not claim integrated agent
accuracy or release readiness until it passes on the owner's machine.

## Experimental protocol

Compare three controlled configurations on at least 20 fixed questions:
A (schema + SQL), B (A + native ontology), C (B + reviewed PDF knowledge).
Use the same model, harness, data, dates, prompts, and execution budgets except
the context being compared. Include aggregation, joins, business definitions,
ambiguity, evidence absence, conflicts, unauthorized data and document rules.

Record actual tool calls, SQL/result IDs, answer and citations, completion and
time; log token usage only if provided. Check against deterministic reference
SQL, correct definitions and original PDF pages. Report answer correctness,
citation correctness, retrieval relevance, refusal/clarification and latency;
separate mechanical checks from human judgments. Analyze unsuccessful runs
as retrieval, SQL, interpretation, access, citation or runtime failures.
No measured accuracy, latency or cost claims yet.

## Engineering evidence

Development used the pinned upstream services, not mocks, for integration tests.
Native service startup, actual model endpoint calls, multimedia processing and
restart retention are recorded in the Git history. Latest regression: 11 backend tests passed; TypeScript/Vite build passed
(with bundle-size warning); real Unity + Omnigent + MCP scope audit passed. Remaining limits: top-ten retrieval recall, scanned PDF
support, single-owner deployment; the full model/harness E2E remains the release gate.

The dependency-branded deployment diagram was regenerated with Graphviz and
visually inspected after rendering, and README shell blocks were syntax-checked.
The Docker credential workaround uses an isolated CLI config; its actual
behavior must be verified on the host with the affected credential store.


CUDA candidate: official b13647 CUDA 12.8 binary and runtime archives downloaded
and SHA-256 matched the GitHub release metadata; extracted paths, loader, version
and absent-device failure verified. Both merged and CPU Compose configs validated
with v2.39.4. VM lacks a GPU and Docker Engine; actual CUDA inference, offload
count, VRAM, throughput and integrated agent acceptance remain unverified.

Native Docker build on the owner's machine completed Unity Catalog, Vhin's web
bundle and the CPU model image, then failed at Omnigent's optional web SPA build
(Node missing in the Python stage). Set upstream `OMNIGENT_SKIP_WEB_UI=true`
for installation; fresh checkout and exact `uv sync --locked --no-dev` passed,
and the headless server created/reopened a persisted session across restart.
Full Docker rebuild and inference remain to be confirmed on the host.

The owner subsequently built both Docker images and observed a healthy model,
real Omnigent launch host, bound session and submitted fixture turn. The app
was still starting and its localhost port was not published (internal-only
bridge). Added a regular app ingress bridge, retaining the isolated model.
Both Compose variants were validated; host port publication and completion of
the fixture turn still need confirmation on the owner's machine.

Owner Docker runner logs confirmed harness spawn, MCP discovery and an HTTP 200
stream from Qwen. CPU preflight expired while processing an approximately 15.7K
token prompt. The optional REPL terminal could not find bubblewrap; it did not
prevent this model request. No sandbox bypass was introduced. Both fixture and
analyst now opt out of unrelated native tool groups. Pinned ToolManager audit:
70 to 9 framework schemas (84,354 to 11,241 JSON bytes). Local llama.cpp
`/apply-template` + `/tokenize` with the same synthetic fixture yielded 20,802
vs 2,766 tokens using the unfiltered static schema sets, not an E2E latency
measurement. The real local Qwen Chat Completions request with the reduced
schema selected `fixture_total`. The preflight now logs public call/output/answer
counts and last status on timeout. Twelve backend tests pass; the complete
Docker fixture (including actual tool execution and final answer) must be rerun.

## V2 checkpoint: context engine

Owner approved replacing the managed-ontology approximation and general agent
runner. The new SQLite context core is independently testable alongside V1
while the integration is replaced. It supports scoped FTS5, exact cosine/RRF,
version review, typed links, evidence and de-duplicated feedback. Authority
signals are deliberately bounded and only applied to retrieval candidates.
The graph signal in this checkpoint is local evidence connectivity, not a
reproduction of Databricks OntoRank. Cloud embeddings and agent integration
remain separate acceptance checks.

- V2 data plane: 17 targeted tests passed; spawned read-only queries, allowlist rejection, timeout, deterministic metric compiler and ontology service startup verified. Cloud embedding still untested.

- Native Gemini SDK loop with injected SDK-shaped responses passed (not live inference).
- Real HTTP API → FastMCP Streamable HTTP → DuckDB spawned worker: net revenue by region returned 3 rows and the certified policy. No key needed for manual metrics.
- Locked CPU Docling/PyMuPDF converted a real two-page PDF, yielding four positioned evidence elements including a table with HTML/Markdown and a crop. Digital PDF tested with OCR off.
- TypeScript/Vite production build passed; 20 targeted tests passed. Compose YAML parsed; Docker daemon and cloud key are not available in this environment.
