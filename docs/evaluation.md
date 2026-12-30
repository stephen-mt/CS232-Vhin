# Evaluation

Vhin evaluates retrieval separately from answer accuracy and structured extraction. Recorded reports and frozen manifests are kept in `evaluation/`; old synthetic artifacts are archived. Import a schema-v2 benchmark JSON in the Evaluation workspace.

## Final experiment package

From a clean checkout with Docker and Compose available, run:

```sh
bash scripts/run_final_evaluation.sh
```

This builds one evaluation image for the current commit and runs independent PDF-text, Docling layout, full OCR, strict Gemini vision, native visual and TAT-QA conditions. Dense text uses the same BGE-small CPU checkpoint throughout. To run selected conditions, append names, e.g. `bash scripts/run_final_evaluation.sh pdf_text layout tatqa`. Use a fresh work directory per condition; downloaded inputs and model caches are shared. Vision requires a configured authorized Gemini model. Native visual requires a real compatible checkpoint; offline/quota failures are recorded. A nonzero exit does not erase completed results.

Return the printed `vhin-evaluation-*.tar.gz` archive containing JSON reports, per-condition logs, source commit, hardware metadata and exit codes. It omits source PDFs, model cache and .env. Review logs before sharing. Timings include cold-start/caching differences; report them as observed, not a controlled throughput experiment.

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

## Managed ontology validation

```sh
uv run --extra mcp pytest backend/tests/test_managed_ontology.py backend/tests/test_ontology_hardening.py backend/tests/test_ontology_mcp.py -q
PYTHONPATH=backend uv run python evaluation/ontology_rank.py
```

The lifecycle tests cover draft/published revision separation, source invalidation, deduplication, exact quotes, fixture model extraction, modeled precedence, hybrid vector coverage, scoped feedback, Manager API and MCP stdio. The four-case offline fixture reports pairwise precedence of certified Pages over deliberately competing observations for BM25 and authority modes, not a general accuracy or latency claim. Hardening regressions include >1,000 catalog assets, pending review for contradictory claims, SQL receipt deduplication and alternate provenance, historical source invalidation, migration, weak-cosine abstention, graph support, independent weight changes, score decomposition, persisted ranking configuration, agent auto-hybrid/fallback and actual dispatch with fixture model output. Live Gemini learning quality, cross-session business-answer accuracy and dense-model retrieval remain separate evaluation tasks. The fixture is not an accuracy benchmark.

Additional ontology regression cases verify version-bound asset certification, sticky deprecation and dependency exclusion across rankers, persisted domain membership, Markdown Page retrieval and source invalidation, catalog-metadata snippet provenance, and deduplicated version-scoped citation usage with legacy weight migration. Model extraction is tested with controlled fixtures; these are not live Gemini quality measurements or proof of parity with Unity Ontology.
