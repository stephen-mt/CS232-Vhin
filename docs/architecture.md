# Architecture

The document pipeline is the product. The agent is an optional consumer of its evidence, with a small read-only semantic ontology, not an ontology control plane.

![Processing and retrieval](../assets/context-flow.svg)

## Processing and representation

The ingestion worker claims queued documents from one SQLite database. Source bytes are hashed and preserved. PyMuPDF rasterizes PDF pages (up to 60 pages, 20 MiB source; capped resolution), or Pillow normalizes a source image. Every page receives a native image evidence anchor. Layout mode runs Docling's layout model and optional OCR, extracts text, tables (raw text, Markdown, HTML), and figure/table crops using normalized top-left bounding boxes. Source image placements missed by layout may be recovered using PyMuPDF. This uses documented size/overlap thresholds, not query-specific rules. Same-page multi-box provenance is united from actual parser coordinates. Vision mode additionally sends explicitly selected visual regions to Gemini for descriptions. Partial recognition/enrichment is recorded. Raster mode skips all layout/OCR and external descriptions.

Evidence records contain source ID/hash, page, type, normalized coordinates, pixel dimensions, relative paths to the page and crop, and extracted representations. Publication and lexical indexing take place atomically. SQLite WAL permits the single worker and API to share local storage. No graph-based retrieval, certification, automatic learning, authority or feedback-based ranking is involved.

## Retrieval

Text, structure and vision representations are nested: raw extracted text; raw + table Markdown; raw + table Markdown + visual description. BM25 operates on an explicitly selected corpus, including scoped corpus statistics. Dense retrieves with cosine similarity from the configured model; RRF combines independent lexical and dense ranks using fixed k=60. Page-aware retrieval fuses element and pooled page rankings and deduplicates physical pages. It is an explicit toggle. The native method encodes real page rasters into multi-vector token representations, stores FP16 vectors and scores by the mean of per-query-token maximum cosine scores (rank-equivalent to summed MaxSim). Model revision is part of native index identity; native search requires access to the original page assets and verifies page hashes against the indexed pixels. Incomplete vector indexes fail closed; no alternate model substitutes for a requested one.

Direct exact scoring and scoped FTS construction favor transparency and small benchmark workloads over large-corpus performance. All text representations are stored in the shared database; vector indexing is explicit.

## Downstream application

The ontology is assembled in the API from the current DuckDB manifest, ready document records, snapshot-bound metric YAML and explicit metadata in ontology/*.yaml. It exposes real schema, grain, keys, concepts and declared relationships. A document may be explicitly linked by its SHA-256; the link is context, not evidence of a claim. BM25 metadata lookup is independent of document ranking. No ranking graph, lifecycle, learning or additional server. Custom snapshots receive actual columns automatically but do not inherit the demo definitions.

Gemini discovers assets with ontology_search, inspects them with ontology_get_asset, searches and inspects document evidence, executes metrics or guarded SQL, and inspects results. Raw agent SQL requires first reading the referenced dataset assets; fixed metrics resolve against the active snapshot and preserve their filters. SQL execution checks snapshot identity. Join declarations inform the model but cannot prove that arbitrary SQL has correct grain. Users choose the retrieval method in session settings; the model chooses tool calls, query wording, bounded retrieval depth, and result pages. The model must explicitly finalize a tool-using turn with validated citations; plain clarifications remain unverified. Document evidence and ontology citation IDs must be observed in that turn. Metric definitions and citations are persisted with the response. Native page citations require actual pixel inspection. Query results are isolated by session. The DuckDB worker is read-only, restricted to registered snapshot tables through SQLGlot and separate from the public API. This is a local workspace, not a multi-tenant security boundary. Source citations are not proof of semantic answer correctness.
