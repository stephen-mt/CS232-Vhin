# Vhin

Ontology-grounded multimodal analytical AI for UIT's Multimedia Computing course.
Vhin composes Unity Ontology, Omnigent with Codex, DuckDB, and Docling behind an
original React/TypeScript analytical workspace and a thin FastAPI adapter.

**Status:** repository foundation and source inspection. No application or verified
end-to-end integration exists yet. Infrastructure feasibility is the next phase;
Gate 1 approval is required before core application implementation.

- [Scope and acceptance criteria](docs/scope.md)
- [Architecture and source evidence](docs/architecture.md)
- [Dependency matrix](docs/dependencies.md)
- [Integration status](docs/integration-status.md)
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
Application folders and launch commands will be added when their integrations work.
