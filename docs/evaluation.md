# Experimental evaluation

The fixed external subsets, annotation manifests, historical JSON reports and source checksums are retained. Old scores use a different ranking implementation; do not compare them as if measured under the same conditions. New runs use the same DocumentStore and retrieval implementation as the app.

## MMLongBench-Doc

Four original PDFs, frozen question indices and source SHA-256 hashes are in evaluation/multimedia_manifest.json. No questions, answers or manually annotated regions are inserted in the index. The experiment compares nested text representations while holding extraction, corpus, question set and k=5 constant. BM25, dense, RRF and page-aware versus element ranking are separate factors. Native pages are a separate independent experiment (rasterization + multi-vector MaxSim). Native and text methods have different retrieval units; compare page-level Recall@5 rather than treating their region rankings as interchangeable.

~~~sh
mkdir -p data/multimedia
docker build --target multimedia-eval -t vhin-multimedia-eval .
docker run --rm --env-file .env -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --download --input-dir /work/input --work-dir /work/run-01 --output /work/result.json
~~~

For a no-API, lexical-only run add --lexical --no-vision. Explicitly choose --processing pdf_text for the embedded-text baseline, --processing layout for Docling, --processing ocr for whole-page OCR, or --processing vision for real Gemini enrichment. The PDF text-layer baseline does not report structure or vision as measured. A requested vision condition requires configured Gemini; it never silently changes to layout. For strict complete Gemini enrichment add --require-vision. For native pages only, add --native-only; set a compatible checkpoint/revision in the environment. Use a fresh work directory for each extraction; --reuse-extraction explicitly reuses the same region outputs with pixel provenance validation. --metadata-only allows metadata-only verification and must not be used as a pixel accuracy claim.

The report contains per-method page Recall@5, hit/MRR/all-pages metrics, modality strata, query timings, extracted region diagnostics, model identity, geometry/crop checks, visual enrichment coverage, indexing costs and storage. Decoding or provider failures remain explicit; a failed dense/native condition is not a lexical result. Partial visual descriptions may be included in exploratory conditions; only complete runs meet the strict vision requirement. Hand-reviewed probes are diagnostic, not an exhaustive crop-level accuracy dataset.

## TAT-QA

The manifest fixes the upstream source Git blob and selection. Obtain the upstream file specified in evaluation/tatqa_manifest.json, then:

~~~sh
uv run --extra local-embedding python evaluation/tatqa.py --input data/tatqa_dataset_test.json --output data/tatqa-new.json
# With a configured model, append --dense to measure cosine and RRF.
~~~

TAT-QA measures retrieval over already parsed paragraphs/tables, not OCR or pixel understanding. It does not fabricate bounding boxes. To evaluate agent answers, first use --prepare /path/to/isolated/documents.db, run an isolated API with that database and a real Gemini model, and call --agent-url http://127.0.0.1:8000 --agent-limit 20. The answer pilot reports conservative exact / numeric matching separately from citation recall; it is not official TAT-QA EM/F1.

## Interpretation

Query latency includes encoding when required; initialization may affect first queries. Indexing time and vector bytes are recorded per representation; SQLite storage includes shared metadata, all persisted lexical representations and any vectors. Pixel assets incur additional storage. Native evaluation reports raster and model-load time and raster bytes. These are local workload costs, not universal throughput or pricing estimates. An unavailable checkpoint or exhausted API quota must be reported as unavailable, not a successful benchmark. Import new report JSON into Evaluation. No historical score should be relabeled as current.

The semantic ontology is a downstream asset catalog. Its metadata lookup, workspace knowledge and explicit relationships do not participate in these document retrieval benchmarks. Previously measured reports remain unchanged. New native measurements include page hash verification during retrieval; report this cost when comparing historical latency.


Processing choices are independent of ranking. For a new processing ablation, keep source bytes, questions, representation/ranker and model versions fixed, then compare PDF text layer, Docling layout and full-page OCR; evaluate optional Gemini enrichment or raster/MaxSim separately. Use actual extraction/grounded evidence, not the agent's choice, as the measurement. The Markdown bundle is an operational export after ingestion; its separate storage/time cost is not included in historical extraction or retrieval measurements. These new modes have not been scored on the existing benchmark reports.

### Recorded text-layer baseline (2026-12-29)

The fixed 37-question, 4-PDF subset was evaluated with real PyMuPDF extraction and BM25. Page Recall@5 was 0.5270 (block ranking) and 0.5878 (page-aware). All four PDFs were processed; one reported partial extraction. No Docling, embedding, vision or native visual inference was run. See multimedia_pdf_text_summary.json for the recorded quality, diagnostics and cost. Reproduce using the same frozen source files:

~~~sh
docker run --rm --env-file .env -v "$PWD/data/multimedia:/work" vhin-multimedia-eval \
  --download --input-dir /work/input --work-dir /work/pdf-text-01 \
  --output /work/pdf-text-01.json --processing pdf_text --lexical --no-vision
~~~


## Schema extraction and chart transcription

Schema extraction is a downstream task separate from the retrieval benchmarks above. Integration tests use real synthetic PDF text extraction, SQLite, typed DuckDB publication and guarded SQL joins, with explicit fixture LLM responses. Tests check rejected source literals, types, checkpoint recovery, visual consent, field provenance and document scope. Chart structure is validated separately from the visual description; no missing numeric value is imputed. These tests do not measure real-model extraction accuracy. Existing retrieval results remain historical; the updated visual prompt may change new vision-enriched indexes. A separate live labeled extraction study is needed before reporting field exact match, citation accuracy, rejection rate or cost.
