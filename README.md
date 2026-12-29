# Vhin

An ontology-grounded analytical workspace. Explore structured data, curate business knowledge, retrieve context, and inspect document evidence in one local workspace.

![Vhin deployment architecture](assets/deployment.svg)

## Quick start

Requires Docker Engine and Docker Compose v2. The first build downloads dependencies; document ingestion downloads CPU models on first use. A GPU and a local chat-model server are not required.

    git clone https://github.com/stephen-mt/CS232-Vhin.git
    cd CS232-Vhin
    cp .env.example .env
    docker compose up --build -d --remove-orphans
    docker compose ps
    curl http://127.0.0.1:8000/api/health

Open **http://127.0.0.1:8000**. The bundled synthetic commerce snapshot has 24,000 orders, seven relational datasets, certified metrics, governed Pages and deliberately conflicting source observations. Catalog, retrieval, manual SQL, charts and Context lab work without a model API key.

### Configure retrieval and the agent

For key-free dense retrieval, set these values in .env:

    EMBEDDING_PROVIDER=local_cpu
    LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
    VHIN_AUTO_INDEX=on

The example embedding model is English-oriented. Choose a supported multilingual model for other corpora and evaluate it before relying on its results.

For chat, obtain a key from [Google AI Studio](https://aistudio.google.com/apikey) and specify exact model IDs available to your account. Cloud embeddings and crop vision are optional.

    GEMINI_API_KEY=your-key
    GEMINI_MODEL=your-function-calling-model-id
    GEMINI_EMBEDDING_MODEL=your-embedding-model-id
    GEMINI_VISION_MODEL=your-vision-model-id

For multimodal document enrichment, configure both the chat model and `GEMINI_VISION_MODEL` with a vision-capable model ID. Leave `GEMINI_EMBEDDING_MODEL` blank if using local CPU embeddings. To use cloud embeddings instead of local vectors, set `EMBEDDING_PROVIDER=gemini`. Do not commit .env or send sensitive data to cloud models. Recreate services after changing configuration:

    docker compose up -d --force-recreate api ontology-mcp ingest-worker

With automatic indexing off, use **Knowledge steward → Knowledge → Overview → Reindex embeddings**. Repeat for larger corpora until no entries remain. Search reports lexical fallback and vector coverage. The health endpoint reports configured providers, not a guarantee that the key, model or quota is valid; the smoke options below exercise actual requests.

### Enable native visual retrieval (optional)

Search original page images with a local multi-vector document retriever, in addition to text and extracted tables. No Gemini key is needed to index or search pixels. The default Docker path uses CPU Torch and downloads the visual model on first use.

    docker compose -f compose.yaml -f compose.visual.yaml up -d --build
    curl http://127.0.0.1:8000/api/health

The administrator service view reports indexed/available pages. Existing current documents are indexed in the background, and new documents use the same index. When Gemini vision is configured, the agent can inspect the retrieved original page or crop in its chat model before citing visual facts. Native image indexing itself remains local. See [deployment](docs/deployment.md) and [evaluation](docs/evaluation.md) for resources and separate pixel-only/fusion measurements.

### Explore the workspace

Choose **Workspace** in the sidebar to switch between local workflows (not accounts or security roles).

- **Business analyst:** start in **Ask Vhin**. Choose an agent, ask questions, and inspect tables, charts, SQL and sources within each answer. Use **Explore data** for the data catalog, SQL editor and certified metrics.
- **Knowledge steward:** open **Knowledge** to browse domains, Pages, learned snippets and the review queue. Select an item to inspect its source, promote a snippet or certify a draft. Overview shows usage and conflicts; Relationships and Context lab expose graph and retrieval behavior. Upload source material under **Documents**.
- **AI administrator:** create or duplicate **Agent profiles**, inspect **Sources & services**, and view the independent TAT-QA retrieval results and live-agent pilot, historical synthetic benchmark and commerce validation under **Evaluation**.

### Commerce demo

Use the **Commerce analyst**, **Finance analyst** or **Fulfillment analyst** profile. Existing Retail analyst sessions remain intact. The new fixture is installed once into existing ontology volumes; custom snapshots do not receive the commerce fixture.

| Demonstration | Where to start |
|---|---|
| Explore actual tables | Explore data → Data catalog → sales or refund_events → Open SQL |
| Authority versus raw retrieval | Knowledge steward → Knowledge → Context lab, Commerce analyst → Authority resolution → Compare retrieval |
| Retrieval graph | Context lab → Graph expansion (query OTD) |
| Conflicting business policy | Context lab → Certified conflict; inspect both certified Pages |
| Scope separation | Context lab → Scope isolation; compare Commerce and Finance analyst |
| Metric and join correctness | AI administrator → Evaluation → Commerce validation |

Suggested analytical questions: “Run the certified on-time delivery rate grouped by carrier”; “Compare completed revenue by customer segment”; “How should I join refund events without double-counting?” In Finance, ask “Compare monthly net revenue to the plan by region.” The sample policies and query templates are explicitly synthetic. The learned examples are historical query templates supplied with the fixture, not claims of observed live model learning.

To enable automatic learning from successful raw SQL (opt-in, provider quota applies), add to .env:

    VHIN_AUTO_LEARN=on
    VHIN_LEARN_DAILY_LIMIT=8

Recreate api and ontology-mcp. Only single-domain profile queries are queued; result rows are never sent. Manual **Propose knowledge** and corrections still create draft Pages for review. Automatic snippets remain observations, not certified business definitions. Re-uploading different content under the same domain/filename retires old automatically learned snippets after successful ingestion; existing curated Pages are preserved.

An optional bearer-token-scoped MCP endpoint lets independent local clients use the same ontology: see [Deployment](docs/deployment.md#scoped-mcp-clients). The local management UI remains single-owner; do not publish it to the internet.

### Multimodal demo

Generate a sample document with text, a table and a vector chart:

    python3 scripts/generate_demo_pdf.py data/retail-policy.pdf --visual

1. Switch to **Knowledge steward → Documents**, choose Retail, upload the PDF, and wait for **Ready**. Initial extraction can take a few minutes.
2. Inspect evidence on pages 1–3, including the table, chart crop and source coordinates. A vision-enriched crop contains a model-generated description; without vision configured, only extraction and text/table retrieval are available.
3. Switch to **Business analyst → Ask Vhin**, choose **Retail analyst**, and ask:
   - "Compare online and in-store return windows using the service-level table. Cite the page."
   - "Which month has the highest on-time delivery rate in the Acme fulfillment chart? Cite the visual evidence."
4. Open the returned evidence to check the original page and bounding box. In **Context lab**, compare hybrid text and multimodal OntoRank. Image crops are converted to text descriptions for retrieval; this is not a joint image/text embedding model.

Identical file content is deduplicated. If you enable vision after uploading a document, upload a different document or a new content revision to exercise enrichment; re-uploading the same bytes returns the existing evidence.

### Validate the demo and reproduce the evaluation

The smoke check uses the public local API and real DuckDB/MCP services. It creates demo conversations and optionally uploads the generated synthetic document:

    python3 scripts/smoke.py
    python3 scripts/demo_eval.py --output commerce-validation.json
    python3 scripts/smoke.py --document data/retail-policy.pdf

Import the commerce report into **Evaluation → Commerce validation → Import run**. It creates scoped sessions and executes eight real API checks (no chat model required); configured search embeddings may consume provider quota.

Add `--index` to test complete text/media vector coverage for the Retail scope (waits for batched indexing). With a configured Gemini model, add `--chat` to validate a real tool-using model turn, or `--learn` to test live draft extraction. When vision is configured, `--document` checks for actual enriched crops and reports skipped or reused evidence. These options can consume quota; a passing lexical smoke alone does not validate dense retrieval or live AI.

Run the 50-question retrieval benchmark inside the ontology container (isolated synthetic corpus, no workspace data changes):

    docker compose exec ontology-mcp python evaluation/run.py --output /tmp/evaluation.json
    docker compose cp ontology-mcp:/tmp/evaluation.json ./evaluation-run.json

Add `--dense` to require real configured embeddings. For a free CPU run, use the local_cpu settings above. The dense run fails rather than silently replacing embeddings with lexical search. Import the JSON into **Evaluation → Synthetic retrieval → Import run**.

**Evaluation → TAT-QA retrieval** opens the frozen independent 481-question benchmark by default, with actual archived lexical and CPU-dense results. **Live agent pilot** shows the separate 20-question Gemini run, including errors. Import new results from `evaluation/tatqa.py` in their corresponding tabs. See [external benchmark setup and measured results](docs/evaluation.md#independent-financial-report-retrieval--tat-qa) for the frozen subset, dense/lexical runs and isolated live-agent evaluation.

### Update and troubleshoot

For an existing checkout, keep your .env and pull without rewriting history:

    git pull --ff-only
    docker compose up --build -d --remove-orphans

    curl http://127.0.0.1:8000/api/health
    docker compose logs --tail=100 api ontology-mcp ingest-worker duckdb-worker
    docker compose down

The expanded fixture is built into the warehouse image; rebuild all services to pick it up, without deleting named volumes. Older saved results keep their original snapshot IDs. Health reports service readiness separately from provider configuration. Stopping preserves V2 volumes; V1 volumes are not migrated or deleted.

## Documentation

- [Architecture and context engine](docs/architecture.md)
- [Deployment and data import](docs/deployment.md)
- [Validation and managed-ontology comparison](docs/evaluation.md)
