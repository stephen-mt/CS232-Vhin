# Vhin engineering instructions

Vhin is an ontology-grounded analytical application for UIT's Multimedia Computing
course. Compose existing infrastructure; do not build another agent framework.

## Repository workflow

- Work on the owner's existing branch and upstream. Do not initialize Git, create
  or switch branches, change remotes/authentication, or edit Git internals.
- Inspect status and preserve unrelated changes before every step.
- Deliver one meaningful checkpoint at a time: implement, inspect diff, validate,
  update `docs/engineering-log.md`, stage only relevant files, commit using
  conventional commits, push to the configured upstream, verify the remote hash,
  and report. Never accumulate completed unpushed steps.
- Stop on failed push, unexpected remote changes, missing credentials, verified
  incompatibility, or an architectural decision requiring owner approval.
- Never force-push, rewrite shared history, commit secrets, hide failing checks,
  or modify/push changes to the Kur and Elu reference projects.
- Log actual commands, results, limitations, and the next step. Do not put a
  commit's own hash into that commit's files. Mocks belong only in labeled tests.

## Locked boundaries

- Unity Catalog OSS's ontology prototype owns authoritative business context.
- Omnigent owns sessions and execution lifecycle; its supported Codex harness (target) or owner-approved
  experimental openai-agents harness owns the agent loop. Do not enable an
  unverified harness or bypass its OS isolation. Verify actual APIs before implementing adapters.
- DuckDB executes approved analytical queries; Docling processes PDFs.
- Vhin owns the React/TypeScript analytical UI and a thin FastAPI integration.
- Support one model endpoint and one working harness. Credentials stay server-side.
- Do not introduce separate ontology, vector, graph, memory, orchestration, or
  model gateway infrastructure. No audio/video ingestion or enterprise writes.
- Restrict SQL filesystem/network/extension access, datasets, time and output;
  a read-only connection alone is insufficient. Harness tools must not bypass it.
- Charts must refer to real validated query results. Business knowledge promotion
  requires human review; conversation content is not authoritative knowledge.
- Expose real tool activity, never private model chain-of-thought.
- Inspect upstream source and licenses; freeze dependencies only after testing.

## Review gates

Proceed independently through small pushed checkpoints, but obtain owner approval
before moving past each gate: (1) architecture/infrastructure feasibility,
(2) core analytical application, (3) multimedia integration, (4) final evaluation
and release. Do not tag or publish a release without approval.

Maintain README and concise documentation for architecture, scope, dependencies,
integration status, engineering history, evaluation, and significant ADRs.
Only create components when their implementation step needs them.
