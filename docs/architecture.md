# Architecture

The document pipeline is the product. The agent is an optional consumer of its evidence, not an ontology control plane.

![Processing and retrieval](../assets/context-flow.svg)

## Processing and representation

The ingestion worker claims queued documents from one SQLite database. Source bytes are hashed and preserved. PyMuPDF rasterizes PDF pages (up to 60 pages, 20 MiB source; capped resolution), or Pillow normalizes a source image. Every page receives a native image evidence anchor. Layout mode runs Docling's layout model and optional OCR, extracts text, tables (raw text, Markdown, HTML), and figure/table crops using normalized top-left bounding boxes. Source image placements missed by layout may be recovered using PyMuPDF. Vision mode additionally sends explicitly selected visual regions to Gemini for descriptions. Partial recognition/enrichment is recorded. Raster mode skips all layout/OCR and external descriptions.

Evidence records contain source ID/hash, page, type, normalized coordinates, pixel dimensions, relative paths to the page and crop, and extracted representations. Publication and lexical indexing take place atomically. SQLite WAL permits the single worker and API to share local storage. No graph, certification, automatic learning, authority or feedback-based ranking is involved.

## Retrieval

Text, structure and vision representations are nested: raw extracted text; raw + table Markdown; raw + table Markdown + visual description. BM25 operates on an explicitly selected corpus, including scoped corpus statistics. Dense retrieves with cosine similarity from the configured model; RRF combines independent lexical and dense ranks using fixed k=60. Page-aware retrieval fuses element and pooled page rankings and deduplicates physical pages. It is an explicit toggle. The native method encodes real page rasters into multi-vector token representations, stores FP16 vectors and scores by the mean of per-query-token maximum cosine scores (rank-equivalent to summed MaxSim). Model revision is part of native index identity. Incomplete vector indexes fail closed; no alternate model substitutes for a requested one.

Direct exact scoring and scoped FTS construction favor transparency and small benchmark workloads over large-corpus performance. All text representations are stored in the shared database; vector indexing is explicit.

## Downstream application

Gemini calls document search, image inspection, registered dataset schema, SQL, fixed demo metric execution and result inspection. Users choose the retrieval method in session settings. Citation IDs must be observed in that turn. Native page citations require actual pixel inspection. Query results are isolated by session. The DuckDB worker is read-only, restricted to registered snapshot tables through SQLGlot and separate from the public API. This is a local workspace, not a multi-tenant security boundary. Source citations are not proof of semantic answer correctness.
