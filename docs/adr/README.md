# Architecture decision records

Create a numbered ADR for significant decisions, especially additional substantial
infrastructure or changes to canonical ownership. Do not create one for each minor
implementation choice. Include context, decision, alternatives, reasoning,
consequences and current status. Link to source evidence and affected contracts.

Accepted project constraints do not imply a passed runtime feasibility gate.
Supersede significant decisions explicitly; do not silently replace the architecture.

- [0001 — Compose existing system owners](0001-compose-existing-owners.md)

Checkpoints use conventional commits and append objective, affected files, actual
validation commands/results, limitations and next step to the engineering log.
Report commit hash, current branch, push result and remote verification after the
commit; never embed that commit's hash into itself. A failed push stops the next
implementation step. Gate summaries require owner approval before the next phase.
