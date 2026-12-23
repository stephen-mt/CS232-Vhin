#!/usr/bin/env bash
# Do not start model-enabled Vhin until a real Omnigent + MCP fixture passes.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PY="$ROOT/.local/omnigent/.venv/bin/python"
[[ -s "${VHIN_LOCAL_KEY_FILE:-/nonexistent}" ]] || {
    echo "Run via bash scripts/run_local_model.sh bash scripts/run_local_agent.sh" >&2; exit 2;
}
"$PY" scripts/smoke_local_harness.py
export VHIN_ENABLE_INFERENCE=1 VHIN_HARNESS=openai-agents
# Separate state avoids relabeling existing Codex sessions.
export VHIN_STATE="${VHIN_STATE:-$ROOT/.local/vhin-local-agent}"
exec bash scripts/run_local.sh "$@"
