# Vhin

Ontology-grounded multimodal analytical AI for UIT's Multimedia Computing course.
Vhin composes Unity Ontology, Omnigent (Codex target; openai-agents local experiment), DuckDB, and Docling behind an
original React/TypeScript analytical workspace and a thin FastAPI adapter.

**Status:** M3 local application implementation. Native Unity retrieval, authorized
DuckDB, Omnigent session integration, Docling PDF sync, ECharts and reviewed native drafts; model-driven analysis remains blocked
pending compatible harness verification. An authenticated local CPU model has
passed tool-call probes, but this VM blocks both tested Omnigent/Codex and
openai-agents execution. See [local application](docs/application.md).

- [Scope and acceptance criteria](docs/scope.md)
- [Architecture and source evidence](docs/architecture.md)
- [Dependency matrix](docs/dependencies.md)
- [Integration status](docs/integration-status.md)
- [Algorithms and component responsibilities](docs/algorithms.md)
- [Evaluation protocol](docs/evaluation.md)
- [Engineering log](docs/engineering-log.md)
- [Repository working rules](AGENTS.md)

The owner manages Git setup. Each meaningful step is independently validated,
committed, pushed, and verified on the configured upstream. Kur and Elu are
read-only historical references, not dependencies.

From the repository root, with Python 3 and Make available:

```sh
make help
make check
make doctor
```

Keep source downloads and local service state under ignored `.local/`, and Python
environments under `.venv/` or `.local/`. `.env.example` is a credential-free
template, not a working service configuration. Never commit generated credentials.
Launch and validation commands: [local application](docs/application.md).
