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

Open **http://127.0.0.1:8000**. A synthetic retail snapshot, certified metrics, ontology browser, manual SQL and charts are available without a model API key.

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

Leave unneeded model IDs blank. To use cloud embeddings instead of local vectors, set `EMBEDDING_PROVIDER=gemini`. Do not commit .env or send sensitive data to cloud models. Recreate services after changing configuration:

    docker compose up -d --force-recreate api ontology-mcp ingest-worker

With automatic indexing off, use **Knowledge steward → Pages & domains → Index embeddings**. Repeat for larger corpora until no entries remain. Search reports lexical fallback and vector coverage.

### Explore the workspace

Choose **Workspace view** in the top bar to switch between local workflows (not accounts or security roles).

- **Business analyst:** Ask Vhin for governed answers and citations, or open **Data explorer** to run Net revenue → Region, SQL, results and charts. Ask Vhin opens the details panel when an answer includes artifacts.
- **Knowledge steward:** Overview shows live retrieval/citation usage. Documents become source-managed **Learned snippets** automatically. Promote an active snippet to a draft Page, review it in **Review queue**, and certify it. Pages & domains supports hierarchical domains, search with ranking details, and relationships.
- **AI administrator:** create agent profiles with dataset/domain/tool scope, inspect knowledge sources and queue status, and run retrieval evaluation.

To enable automatic learning from successful raw SQL (opt-in, provider quota applies), add to .env:

    VHIN_AUTO_LEARN=on
    VHIN_LEARN_DAILY_LIMIT=8

Recreate api and ontology-mcp. Only single-domain profile queries are queued; result rows are never sent. Manual **Propose knowledge** and corrections still create draft Pages for review. Automatic snippets remain observations, not certified business definitions. Re-uploading different content under the same domain/filename retires old automatically learned snippets after successful ingestion; existing curated Pages are preserved.

An optional bearer-token-scoped MCP endpoint lets independent local clients use the same ontology: see [Deployment](docs/deployment.md#scoped-mcp-clients). The local management UI remains single-owner; do not publish it to the internet.

Generate a sample document with text, a table and a vector chart:

    python3 scripts/generate_demo_pdf.py data/retail-policy.pdf --visual

### Validate the demo and reproduce the evaluation

The smoke check uses the public local API and real DuckDB/MCP services. It creates demo conversations and optionally uploads the generated synthetic document:

    python3 scripts/smoke.py
    python3 scripts/smoke.py --document data/retail-policy.pdf

Add `--index` to test real configured embeddings. With a configured Gemini model, add `--chat` to validate a real tool-using model turn, or `--learn` to test live draft extraction. These options send source data to your model and may consume quota.

Run the 50-question retrieval benchmark inside the ontology container (isolated synthetic corpus, no workspace data changes):

    docker compose exec ontology-mcp python evaluation/run.py --output /tmp/evaluation.json
    docker compose cp ontology-mcp:/tmp/evaluation.json ./evaluation-run.json

Add `--dense` to require real configured embeddings. For a free CPU run, use the local_cpu settings above. The dense run fails rather than silently replacing embeddings with lexical search. Import the JSON into **Evaluation → Import run**.

### Update and troubleshoot

For an existing checkout, keep your .env and pull without rewriting history:

    git pull --ff-only
    docker compose up --build -d --remove-orphans

    curl http://127.0.0.1:8000/api/health
    docker compose logs --tail=100 api ontology-mcp ingest-worker duckdb-worker
    docker compose down

Health reports service readiness separately from provider configuration. Stopping preserves V2 volumes; V1 volumes are not migrated or deleted.

## Documentation

- [Architecture and context engine](docs/architecture.md)
- [Deployment and data import](docs/deployment.md)
- [Validation and managed-ontology comparison](docs/evaluation.md)
