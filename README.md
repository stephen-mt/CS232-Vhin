# Vhin

**Multimodal document processing, retrieval and structured extraction.**

Compare text, table, vision-enriched and native visual retrieval over inspectable source evidence. An optional Data Agent combines that evidence with a lightweight semantic ontology and structured data.

![Vhin architecture](assets/deployment.svg)

## Quick start

Requirements: Docker Engine with Compose v2 and internet access for initial dependencies and model downloads.

```sh
git clone https://github.com/stephen-mt/CS232-Vhin.git
cd CS232-Vhin
cp .env.example .env
docker compose up -d --build
```

Open [localhost:8000](http://127.0.0.1:8000). Check startup with `docker compose ps` and `docker compose logs -f api ingest-worker`. If Documents reports the ingestion worker is offline, run `docker compose up -d ingest-worker` (or restart it if already running). Queued files are retained.

### Configure optional models

BM25, document inspection and manual SQL work without an API key. Set the following in `.env` only if needed.

| Feature | Configuration |
|---|---|
| Data Agent and schema extraction | `GEMINI_API_KEY`, `GEMINI_MODEL` |
| Visual descriptions | `GEMINI_API_KEY`, `GEMINI_VISION_MODEL` |
| Local embeddings | `EMBEDDING_PROVIDER=local_cpu`, `LOCAL_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5` |
| Gemini embeddings | `EMBEDDING_PROVIDER=gemini`, `GEMINI_EMBEDDING_MODEL` |

Use model IDs available to your account. Apply settings with `docker compose up -d --force-recreate api ingest-worker`.

For native page embeddings and MaxSim, enable the CPU visual override:

```sh
docker compose -f compose.yaml -f compose.visual.yaml up -d --build
```

## Explore the workspace

| View | Workflow |
|---|---|
| **Documents** | Stage sources in the volume inbox, choose processing, inspect evidence, export Markdown and extract typed records. |
| **Ontology** | Explore domains, datasets and metrics; add business knowledge linked to source evidence. |
| **Search** | Choose representation and ranking; build a vector index if required. Rebuild regenerates only the selected representation/model and document scope. |
| **Data Agent** | Ask questions with citations, run SQL and visualize results. |
| **Evaluation** | Inspect recorded results or import a new benchmark report. |

Generate a small demo PDF with a table and chart:

```sh
python3 scripts/generate_demo_pdf.py data/retail-policy.pdf --visual
```

Upload the file through Documents or stage it in the shared volume:

```sh
docker compose cp data/retail-policy.pdf api:/data/volume/inbox/
```

In **Documents → Volume inbox**, inspect the source and choose an extraction method, or select **Process with agent** to delegate the choice. Successful jobs produce a Markdown bundle under `/data/volume/processed/<document-id>/`. Copy the bundles to your machine:

```sh
docker compose cp api:/data/volume/processed ./data/exports
```

See [processing methods and volume workflow](docs/deployment.md#document-processing).

### Turn documents into a SQL dataset

Generate three synthetic invoices directly in the volume inbox:

```sh
docker compose exec -T api python - /data/volume/inbox < scripts/generate_invoice_demo.py
```

1. In **Documents → Volume inbox**, process the invoices using **PDF text layer**. Wait until all three are ready.
2. Open **Extract data**. Select the three documents, enter dataset name `invoices`, and define the required fields below.
3. Run extraction. Inspect field values and their source quotes. The third invoice deliberately lacks an amount.
4. Publish accepted records. Vhin creates a typed DuckDB table and a companion field-evidence table. Find both in **Ontology** and query in **Data Agent**.

| Field | Type | Description |
|---|---|---|
| invoice_id | Text | Invoice identifier |
| total | Decimal | Invoice total, without currency |
| due_date | Date | Payment due date |

Ask the agent: "Find the total amount of the published invoices and show the source of the first invoice's total." Model output is not guaranteed; rejected records remain visible. For chart-derived fields, explicitly enable visual transcriptions and inspect the original image.

## Documentation

[Architecture](docs/architecture.md) · [Deployment](docs/deployment.md) · [Evaluation](docs/evaluation.md)

Existing v3 volumes retain documents and sessions across upgrades. Use `docker compose down` without `-v` to preserve data. Never commit API keys.
