# Dependency matrix

Gate-level dependency freeze is pending; the VM versions used for M2/M3 are recorded here. Inspection snapshots are
recorded in [architecture](architecture.md); an installed CLI is not proof of
compatibility. Do not automatically upgrade core dependencies or change global
installations for an experiment. Prefer isolated environments and existing locks.

| Component | Evidence / candidate | License evidence | Validation state |
| --- | --- | --- | --- |
| Unity Catalog ontology | `b71d00c6a4ce56a24d05c8c3d056de25d1f749cf` on ontology branch | Repository LICENSE: Apache-2.0 | Packaged, authorized demo loaded and live native MCP tested |
| unitycatalog-knowledge | Same tree; package `0.1.0.dev0`, Python >=3.11 | pyproject: Apache-2.0 | Installed with demo/RDF extras in isolated VM environment |
| Omnigent | Inspected `2f593625cb5b90a39d8558c958d5db1713e0e608`, package `0.28.0.dev0`, Python >=3.12 | Repository LICENSE: Apache-2.0 | Takeover VM: exact source + matching SDKs, loopback session persisted across restart |
| llama.cpp / Qwen3 | b13647 / Qwen3-4B-Instruct-2507 Q4_K_M (pinned revision + checksum in installer) | llama.cpp MIT; upstream Qwen3 Apache-2.0, artifact/model notice review pending gate freeze | Local endpoint actual function calls passed |
| openai-agents | Existing Omnigent SDK executor, from pinned tree | Existing dependency, Apache-2.0 SDK | Real host startup and MCP discovery passed; Unix socket blocked |
| Codex | Original CLI 0.153.2; takeover VM 0.172.0-alpha.2; app-server adapter inspected | Upstream license check pending | Version command only; no model task |
| DuckDB | Ontology demo requests 2.0.1 | Installed metadata: MIT | Synthetic engine and authorized demo SQL MCP count/denial passed |
| Docling / model weights | Docling 2.159.2, core 2.110.0; Torch 2.16.0+cpu, torchvision 0.29.2+cpu | Package MIT, Heron Apache-2.0, model artifacts CDLA-Permissive-2.0 (local metadata/cards) | CPU two-page text/table extraction and native source sync passed |
| FastAPI | 0.162.0 | Installed metadata MIT | Real API smoke passed |
| React / TypeScript / Tailwind | 19.3.1 / 5.9.3 / 4.3.5 (npm lock) | MIT / Apache-2.0 / MIT | Production build passed |
| shadcn/ui | Optional, only if useful | Component/dependency review pending | Not introduced |
| Apache ECharts | 6.1.0 (npm lock) | Apache-2.0 | Build and actual chart-data API validation passed; browser visual check pending |
| Kur / Elu | Historical snapshots, not runtime dependencies | No top-level license found | Inspection only; no code copied |

Host inventory: Git 2.54.0, Python 3.13.5, uv 0.8.22, Java 21.0.11, Node
22.22.0, npm 10.9.4, Docker client/server 29.5.3. `buf` was not on PATH.
Use `make doctor` to reproduce the tool inventory; it does not inspect credentials.

Before adopting a release/commit: record the installation command, Python/Node/JDK
requirements, transitive lock strategy, license/notice obligations, live integration
results and remaining limitations. Freeze only the tested combination at M1.10.
Package and model-weight rights are separate checks. Preserve notices when adapting
upstream code. Substantial infrastructure needs an ADR before introduction.
