# Evaluation protocol

Status: planned; no accuracy, latency, tokens, costs or retrieval metrics measured.
Research question: does governed business context improve analytical correctness
and reliability while the model, harness, SQL engine and datasets remain constant?

| Group | Available business context |
| --- | --- |
| A | Schema metadata and approved SQL tools |
| B | Same setup plus native Unity Ontology retrieval |
| C | Same setup plus ontology knowledge derived from PDFs |

Start from the official Unity Ontology knowledge-demo evaluation. Use at least 20
questions across aggregations, joins, business metrics, ambiguous terms, multi-step
investigation, document rules, insufficient evidence and conflicting knowledge.
Include cases requiring clarification or abstention. Use synthetic retail data and
fixed reporting dates rather than a changing interpretation of "last month".

Before runs, record model identity, endpoint, harness/runtime versions, dataset and
knowledge versions, question-set revision, applicable instructions, execution/token
budgets and conditions. Keep these constant where possible; disclose differences.
Gold answers should be deterministic SQL values or explicit acceptable behaviors
with provenance. Document-dependent cases must identify the original PDF and page.

Measure answer, SQL, business-definition and citation correctness, evidence
availability, retrieval effectiveness, tool counts and end-to-end time. Record
usage only if exposed, cost only with verifiable pricing and usage. Unknown values
remain unknown, never zero. Distinguish mechanical comparisons from human judgments.

Each run needs a question/group ID, source versions, actual tool observations,
executed SQL/result reference, answer/citations, terminal status, timing and available
usage. Exclude secrets and private model reasoning from saved traces. Label test
mocks clearly and never count them as integration/evaluation successes.

Failure analysis distinguishes retrieval, metric interpretation, SQL, tool access,
missing evidence, citation and runtime errors. Fix verified problems separately,
then run relevant regression checks. Preserve failed runs; do not select only easy
questions or successful outputs. Evaluation commands will be added with the actual
runner at M4, not documented as runnable before implementation.
