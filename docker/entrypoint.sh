#!/usr/bin/env bash
set -euo pipefail
cd /app
case "${VHIN_MODE:-local}" in
  local)
    # Real MCP/model fixture must pass before enabling the agent runtime.
    exec bash scripts/run_local_agent.sh "$@"
    ;;
  off)
    export VHIN_ENABLE_INFERENCE=0
    exec bash scripts/run_local.sh "$@"
    ;;
  *)
    echo "VHIN_MODE must be local or off" >&2
    exit 2
    ;;
esac
