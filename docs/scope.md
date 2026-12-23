# Scope

## Product

A self-hosted, description-driven analytical agent for synthetic retail data.
Users configure its name, description, instructions, business domain, approved
datasets, model endpoint, and tools. The existing harness chooses how to retrieve
context, inspect schemas, run SQL, investigate, clarify, and answer with evidence.
There is no separate scripted workflow for each business question.

Exactly three product areas:

- **Analyze:** agent selector, saved conversations, streaming responses and actual
  tool activity, tables/charts, SQL inspection, citations, follow-up questions,
  clarification, cancellation when supported, and useful failure/empty states.
- **Agents:** declarative configuration mapped to supported Omnigent fields,
  including authorized datasets and domains.
- **Knowledge:** native ontology browsing, CSV/Parquet registration and schema
  inspection, PDF ingestion with source pages, and human-reviewed knowledge drafts.

## Locked stack and limits

| Responsibility | Component |
| --- | --- |
| Governed business definitions and retrieval | Unity Catalog OSS ontology prototype |
| Sessions, events and runtime lifecycle | Omnigent OSS |
| Agent loop | Supported Omnigent Codex integration; one harness |
| Inference | One configurable compatible endpoint; Unity Gateway preferred when available |
| Approved local analytical queries | DuckDB; CSV and Parquet |
| Unstructured ingestion | Docling; PDFs only |
| Application API | Thin FastAPI adapter |
| Interface | React, TypeScript, Tailwind; shadcn/ui where useful |
| Charts | Apache ECharts; line, bar, pie/donut, scatter, KPI and tables |

No custom agent framework, harness, meta-harness, LangGraph graph, ontology store,
vector/graph database, retrieval optimizer, memory engine, model gateway, or OCR
model. No Trino, Spark, Kafka, Kubernetes, streaming ingestion, autonomous
enterprise writes, complex multi-agent orchestration, full enterprise multi-tenancy,
audio/video processing, or Databricks branding/interface reproduction.

## Acceptance

Completion requires real configured agents, ontology MCP context, constrained SQL,
multi-turn investigations, persistent sessions, PDF-derived evidence with page
provenance, validated charts from executed results, inspectable SQL/citations,
and draft-only knowledge suggestions until authorized human publication.

Evaluation compares schema+SQL, ontology+SQL, and PDF-enriched ontology+SQL using
the same model, harness, datasets, questions and budgets. At least 20 questions
must cover aggregations, joins, metric rules, ambiguity, investigation, document
rules, missing evidence and conflicts, including clarification/abstention cases.
Report measured metrics only and make setup/evaluation reproducible.

## Milestones and owner gates

| Phase | Exit evidence | Approval before |
| --- | --- | --- |
| M0 foundation | Clean baseline, working rules, scope, workspace and documentation | No gate; continue to M1 |
| M1 feasibility / Gate 1 | Live ontology/demo/MCP, Omnigent sessions, Codex authentication/events/tool restrictions, SQL and an evidenced analytical answer; tested dependency pins | M2 application |
| M2 core / Gate 2 | Real agent configuration, chat, activity, datasets, results, knowledge browsing and reopened conversations; integration checks | M3 multimedia |
| M3 multimedia / Gate 3 | PDF extraction/sync/citations, validated ECharts and human-reviewed drafts; mixed data/document tests | M4 evaluation |
| M4 evaluation / Gate 4 | Controlled comparisons, failure analysis, regression checks, reproducible setup and final report | Final release/tag |

A failed push, missing credential/permission, incompatible dependency, or material
architecture decision pauses the affected work for the owner. No gate is approved
yet. Future-work ideas remain deferred unless explicitly approved.
