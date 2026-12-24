# Vhin

An ontology-grounded analytical workspace for exploring structured data, business knowledge and multimedia evidence.

![Vhin architecture](assets/deployment.svg)

## Quick start

Requires Docker Engine and Docker Compose v2. The first build downloads dependencies; Docling downloads CPU models on its first document extraction. No GPU or local chat-model server is required.

    git clone https://github.com/stephen-mt/CS232-Vhin.git
    cd CS232-Vhin
    cp .env.example .env
    docker compose up --build -d --remove-orphans
    docker compose ps

Open **http://127.0.0.1:8000**. The included synthetic retail snapshot, certified metrics, ontology browser, manual SQL and charts work without an API key.

### Configure conversational analysis

Create a key in [Google AI Studio](https://aistudio.google.com/apikey). In .env, set the key and exact model IDs available to your account:

    GEMINI_API_KEY=your-key
    GEMINI_MODEL=your-function-calling-model-id
    GEMINI_EMBEDDING_MODEL=your-embedding-model-id
    GEMINI_VISION_MODEL=your-vision-model-id

Model availability and quotas change. Leave the embedding or vision model blank to disable that component. Do not commit .env. Use public or synthetic data with cloud models.

    docker compose up -d --force-recreate api ontology-mcp ingest-worker

In **Ontology**, click **Index embeddings** to enable dense retrieval; repeat for larger corpora until no entries remain. Alternatively set VHIN_AUTO_INDEX=on before recreating the ontology service. For local CPU embeddings, see [Deployment](docs/deployment.md).

### Explore

- **Workspace:** run Net revenue → Region, inspect the result and SQL, create a chart, or ask your configured agent.
- **Ontology:** inspect definitions, ranking details and relationships; create a draft, certify it, or supersede a previous version.
- **Documents:** upload a PDF/image, wait for extraction, inspect the original page and highlighted crop, then review draft knowledge in Ontology.
- **Agents:** create an agent with chosen domains, datasets and capabilities. Each conversation retains its profile and executed results.

Generate an example document for upload:

    python3 scripts/generate_demo_pdf.py data/retail-policy.pdf

### Stop / troubleshoot

    curl http://127.0.0.1:8000/api/health
    docker compose logs --tail=100 api ontology-mcp ingest-worker duckdb-worker
    docker compose down

Health reports service readiness separately from model configuration. Stopping preserves V2 volumes. V1 volumes are not migrated or deleted.

## Documentation

[Architecture](docs/architecture.md) · [Deployment and data import](docs/deployment.md) · [Validation and evaluation](docs/evaluation.md)
