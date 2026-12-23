# ADR 0001 — Compose existing system owners

- **Status:** accepted project constraint; implementation feasibility pending Gate 1.
- **Context:** the owner locks Unity Ontology, Omnigent/Codex, DuckDB, Docling and
  React/ECharts. Kur and Elu demonstrate the cost of owning custom orchestration,
  retrieval, semantic release and execution infrastructure.
- **Decision:** Vhin implements thin application adapters and an original
  analytical UI. Preserve canonical ownership in [architecture](../architecture.md).
  Initially investigate Omnigent's `codex` app-server integration. Introduce no
  additional substantial infrastructure before documenting a verified need.
- **Alternatives considered:** porting Elu's graph/retrieval/releases; direct
  Codex orchestration with Vhin-owned sessions; an independent ontology store.
- **Reasoning:** these alternatives duplicate locked upstream responsibilities
  and increase implementation and evaluation scope. Source inspection finds
  candidate supported APIs for the required composition.
- **Consequences:** prototype limitations remain visible. Live event, authentication,
  authorization and tool-restriction checks are mandatory. A missing upstream
  capability triggers a documented owner decision, not a silent replacement.
