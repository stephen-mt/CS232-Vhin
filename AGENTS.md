# Vhin engineering instructions

Vhin is an ontology-grounded analytical application.
Compose existing infrastructure; do not build another agent framework.

## Repository workflow

- Work on the owner's existing branch and upstream. Do not initialize Git, create
  or switch branches, change remotes/authentication, or edit Git internals.
- Inspect status and preserve unrelated changes before every step.
- Deliver one meaningful checkpoint at a time: implement, inspect diff, validate,
  update `docs/evaluation.md`, stage only relevant files, commit using
  conventional commits, push to the configured upstream, verify the remote hash,
  and report. Never accumulate completed unpushed steps.
- Stop on failed push, unexpected remote changes, missing credentials, verified
  incompatibility, or an architectural decision requiring owner approval.
- Never force-push, rewrite shared history, commit secrets, hide failing checks,
  or modify/push changes to the Kur and Elu reference projects.
- Log actual commands, results, limitations, and the next step. Do not put a
  commit's own hash into that commit's files. Mocks belong only in labeled tests.

## Locked boundaries (V2 owner-approved)

- Vhin owns the shared ontology: typed/versioned knowledge, evidence, scoped hybrid
  retrieval, transparent authority ranking and feedback. Human review certifies
  knowledge; generated chat claims never automatically become authoritative.
- Native Gemini function calling owns analytical decisions; no keyword router,
  coding-agent runtime or fixed query pipeline. Single local owner, separate agent scopes.
- SQLite has explicit service ownership. DuckDB executes read-only approved
  queries in an isolated worker; Docling handles documents. No arbitrary execution,
  enterprise writes or external infrastructure beyond configured model provider.
- Model credentials stay server-side. Only bounded evidence and result previews go
  to the configured provider; use synthetic/public data with unpaid cloud API.
- Charts derive from validated results. Expose public tool activity, not private
  reasoning. Verify real dependencies and report any untested host/cloud checks.

## Review gates

Proceed independently through small pushed checkpoints, but the owner approved this V2 refactor through integration; record evidence at each gate: (1) architecture/infrastructure feasibility,
(2) core analytical application, (3) multimedia integration, (4) final evaluation
and release. Do not tag or publish a release without approval.

Maintain README and exactly three concise documents for architecture, deployment and evaluation. Keep detailed historical evidence in Git.
Only create components when their implementation step needs them.
