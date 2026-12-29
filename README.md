# Vhin

**A benchmark-driven multimodal document processing and retrieval system.**

Vhin turns PDF and image sources into inspectable evidence, and compares retrieval over extracted text, table structure, visual descriptions and native page embeddings. A lightweight semantic ontology connects registered data assets, metrics, business concepts and document references. The optional Data Agent demonstrates how to use that context alongside retrieved evidence and read-only structured data.

![Vhin architecture](assets/deployment.svg)

## Run locally

Requirements: Docker Engine with Compose v2, internet access for initial dependencies/model downloads, and sufficient RAM for Docling. BM25 and manual SQL do not require an API key.

~~~sh
git clone https://github.com/stephen-mt/CS232-Vhin.git
cd CS232-Vhin
cp .env.example .env
docker compose up -d --build --remove-orphans
docker compose ps
~~~

Open **http://127.0.0.1:8000**. Inspect startup with docker compose logs -f api ingest-worker.

### Optional models

Edit .env before starting or recreating containers:

| Setting | Purpose |
|---|---|
| GEMINI_API_KEY and GEMINI_MODEL | Data Agent |
| GEMINI_API_KEY and GEMINI_VISION_MODEL | Visual descriptions during ingestion |
| EMBEDDING_PROVIDER=local_cpu and LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5 | Local text embeddings, dense and RRF |
| EMBEDDING_PROVIDER=gemini and GEMINI_EMBEDDING_MODEL | Gemini text embeddings |

Use actual model IDs available to your account. Apply changes with docker compose up -d --force-recreate api ingest-worker. Never commit API keys.

Native visual retrieval is optional; the first index downloads the checkpoint:

~~~sh
docker compose -f compose.yaml -f compose.visual.yaml up -d --build
~~~

The supplied override uses CPU. Checkpoint or quota failures are reported, not silently replaced.

## Use Vhin

1. **Documents:** upload a PDF or image. Choose Layout and OCR, Layout + visual descriptions, or Raster only. Inspect the original page, region and extracted representation.
2. **Search:** choose a representation, ranking algorithm and optional page-aware ranking. For dense, hybrid or native visual search, build the corresponding index first.
3. **Evaluation:** run the external benchmark scripts, then import their JSON reports. Historical reports are labeled separately.
4. **Ontology:** browse real snapshot tables, metric definitions, business concepts and declared join grain. Document assets link to the original evidence.
5. **Data Agent:** ask questions with document citations, or query the demonstration DuckDB snapshot in the SQL editor, run a defined metric and visualize results. Chat requires Gemini; SQL does not.

To try a synthetic source, run python3 scripts/generate_demo_pdf.py data/retail-policy.pdf --visual. Upload the generated PDF and search for return policy or fulfillment performance.

## Retrieval methods

| Representation | Ranking | Required processing |
|---|---|---|
| Text only | BM25 / cosine / RRF | Layout and OCR |
| Structure aware | BM25 / cosine / RRF | Layout and OCR |
| Vision enriched | BM25 / cosine / RRF | Layout + visual descriptions |
| Native visual | Multi-vector MaxSim | Raster only (or either layout method) |

Page-aware search is a separate factor for text methods. Missing visual descriptions are disclosed. A requested vector model must be available and indexed before search.

## Experiment and inspect

See [Architecture](docs/architecture.md), [Deployment](docs/deployment.md) and [Evaluation](docs/evaluation.md) for benchmark protocols, costs, reproducibility and limitations.

This workspace uses v3-* volumes. Upgrading within v3 preserves documents and sessions; older v2 volumes are not migrated or deleted. Stop with docker compose down (without -v to preserve data).
