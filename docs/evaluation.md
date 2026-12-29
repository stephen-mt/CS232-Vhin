# Evaluation

Vhin evaluates retrieval separately from answer accuracy and structured extraction. Recorded reports and frozen manifests are kept in `evaluation/`; old synthetic artifacts are archived. Import a schema-v2 benchmark JSON in the Evaluation workspace.

## MMLongBench-Doc

The frozen subset contains 37 questions over four original PDFs. The manifest fixes question indices and source hashes. Answers and manually annotated regions are not inserted into the index.

```sh
mkdir -p data/multimedia
docker build --target multimedia-eval -t vhin-multimedia-eval .
docker run --rm --env-file .env -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --download --input-dir /work/input --work-dir /work/run-01 --output /work/result.json
```

| Option | Condition |
|---|---|
| `--processing pdf_text --lexical --no-vision` | Embedded-text baseline, no API |
| `--processing layout --no-vision` | Docling layout |
| `--processing ocr --no-vision` | Full-page OCR |
| `--processing vision --require-vision` | Strict vision-enriched extraction |
| `--native-only` | Page pixels and MaxSim |

Use fresh work directories for independent processing runs; `--reuse-extraction` reuses the indexed regions and verifies their pixel provenance. `--metadata-only` is not pixel validation. Hold source, questions and model versions fixed when comparing retrieval methods. Compare native/region methods on page-level Recall@5.

The recorded real PyMuPDF + BM25 baseline (2026-12-29) reports page Recall@5 of **0.5270** (block) and **0.5878** (page-aware). No Docling, vision, dense or native visual model was run for that baseline. See `multimedia_pdf_text_summary.json`.

## TAT-QA

This benchmark evaluates retrieval from pre-parsed text and tables, not visual extraction. Obtain the exact file specified by `evaluation/tatqa_manifest.json`.

```sh
uv run --extra local-embedding python evaluation/tatqa.py \
  --input data/tatqa_dataset_test.json --output data/tatqa-new.json
```

Append `--dense` with a configured embedding model. For a live answer pilot, prepare an isolated database with `--prepare /path/to/documents.db`, launch the API against that database, then use `--agent-url http://127.0.0.1:8000 --agent-limit 20`. Numeric/exact match and citation recall are separate; this is not official TAT-QA EM/F1.

## Interpretation

- Report retrieval quality (Recall@5, MRR, nDCG or page coverage), latency, indexing cost and storage separately.
- Report model/checkpoint failures or partial enrichment explicitly; no silent fallback. Historical results are not new measurements of the current version.
- Keep ontology, agent answers and Markdown exports outside retrieval scores.
- Classification and extraction tests use actual PDF parsing, fixture model responses and DuckDB to verify source quotes, abstention, field types, conflicting batches, scoped metadata, incremental reuse and publication. Live classification accuracy, field accuracy, chart accuracy and rejection rates require separately labeled model evaluation. No retrieval benchmark is changed by these workflows.

## Tests

```sh
uv run --locked pytest -q
cd frontend && npm ci && npm test && npm run build
```

For a running stack, use `python3 scripts/smoke.py --document data/retail-policy.pdf --processing layout` with httpx installed. Add `--index` or `--chat` only with configured models. Unit/integration tests are not live-model benchmarks.

Imported schema-v2 reports are checked for basic shape and valid metric ranges. The interface never runs an experiment by importing a file; archived results remain historical measurements.
