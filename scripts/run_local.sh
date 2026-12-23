#!/usr/bin/env bash
# Start real upstream services and Vhin in isolated local state.
# Prerequisites: exact upstream checkouts/environments from docs/feasibility.md.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
OMNI_ENV="$ROOT/.local/omnigent/.venv"
PY="$OMNI_ENV/bin/python"
UC="$ROOT/.local/unitycatalog"
DEMO="$UC/examples/knowledge-demo/run_demo.sh"
export PYTHONPATH="$ROOT/backend"
export VHIN_STATE="${VHIN_STATE:-$ROOT/.local/vhin}"
export UC_DEMO_DATA_DIR="${UC_DEMO_DATA_DIR:-$ROOT/.local/uc-auth-state}"
export UC_PORT="${UC_PORT:-18080}"
export VHIN_UC_URL="http://127.0.0.1:$UC_PORT"
export VHIN_UC_TOKEN_FILE="$UC_DEMO_DATA_DIR/analyst.token"
export VHIN_RETAIL_ROOT="$UC_DEMO_DATA_DIR/retail"
export VHIN_OMNI_URL="http://127.0.0.1:${VHIN_OMNI_PORT:-16767}"
export OMNIGENT_DATA_DIR="$VHIN_STATE/omnigent"
export OMNIGENT_CONFIG_HOME="${OMNIGENT_CONFIG_HOME:-$VHIN_STATE/omni-config}"
export OMNIGENT_DISABLE_TELEMETRY=1 OMNIGENT_NO_UPDATE_CHECK=1 DO_NOT_TRACK=1
export HF_HUB_DISABLE_TELEMETRY=1
export PATH="$OMNI_ENV/bin:$PATH"
if [[ -x "$ROOT/.local/jdk/bin/javac" ]]; then
    export JAVA_HOME="$ROOT/.local/jdk"
    export PATH="$JAVA_HOME/bin:$PATH"
fi
umask 077
mkdir -p "$VHIN_STATE" "$OMNIGENT_DATA_DIR" "$OMNIGENT_CONFIG_HOME"
if [[ ! -f "$OMNIGENT_CONFIG_HOME/config.yaml" ]]; then printf 'telemetry: false\n' > "$OMNIGENT_CONFIG_HOME/config.yaml"; fi
# Inference is a separately gated local experiment. Do not inherit a user's
# provider login, keys or Unity operator credential into the Omnigent host.
host_pid=""
omni_home="$VHIN_STATE/omni-home"
mkdir -p "$omni_home" "$VHIN_STATE/runtime-workspace"
if [[ "${VHIN_ENABLE_INFERENCE:-0}" == 1 ]]; then
    [[ "${VHIN_HARNESS:-}" == openai-agents && "${VHIN_PROVIDER:-}" == vhin-local && "${VHIN_LOCAL_MODEL_URL:-}" == http://127.0.0.1:18090/v1 && -s "${VHIN_LOCAL_KEY_FILE:-/nonexistent}" ]] || {
      echo "Use scripts/run_local_agent.sh for the verified local-provider preflight." >&2; exit 2;
    }
    export OMNIGENT_CONFIG_HOME="$VHIN_STATE/omni-local-config"
    mkdir -p "$OMNIGENT_CONFIG_HOME"
    "$PY" - <<'PYCFG'
import os,yaml
from pathlib import Path
cfg={"telemetry":False,"providers":{"vhin-local":{"kind":"local","openai":{
    "base_url":os.environ["VHIN_LOCAL_MODEL_URL"],"wire_api":"chat",
    "api_key_ref":"env:VHIN_LOCAL_API_KEY","context_window":16384,
    "models":{"default":os.environ["VHIN_MODEL"]}}}}}
(Path(os.environ["OMNIGENT_CONFIG_HOME"])/"config.yaml").write_text(yaml.safe_dump(cfg))
PYCFG
fi
run_omni(){
    # Run as the process launched by the caller so cleanup owns it.
    if [[ "${VHIN_ENABLE_INFERENCE:-0}" == 1 ]]; then
        key="$(cat "$VHIN_LOCAL_KEY_FILE")"
    else key=""; fi
    exec env -i PATH="$PATH" HOME="$omni_home" LANG=C.UTF-8 \
      XDG_CONFIG_HOME="$omni_home/config" XDG_CACHE_HOME="$omni_home/cache" CODEX_HOME="$omni_home/codex" \
      OMNIGENT_DATA_DIR="$OMNIGENT_DATA_DIR" OMNIGENT_CONFIG_HOME="$OMNIGENT_CONFIG_HOME" \
      OMNIGENT_DISABLE_TELEMETRY=1 OMNIGENT_NO_UPDATE_CHECK=1 DO_NOT_TRACK=1 OPENAI_AGENTS_DISABLE_TRACING=1 \
      VHIN_LOCAL_API_KEY="$key" "$OMNI_ENV/bin/omnigent" "$@"
}
omni_pid=""; api_pid=""; uc_started=0
cleanup(){
    if [[ -n "$api_pid" ]]; then kill "$api_pid" 2>/dev/null || true; wait "$api_pid" 2>/dev/null || true; fi
    if [[ -n "$host_pid" ]]; then kill "$host_pid" 2>/dev/null || true; wait "$host_pid" 2>/dev/null || true; fi
    if [[ -n "$omni_pid" ]]; then kill "$omni_pid" 2>/dev/null || true; wait "$omni_pid" 2>/dev/null || true; fi
    if [[ "$uc_started" == 1 ]]; then bash "$DEMO" down > "$VHIN_STATE/uc-down.log" 2>&1 || true; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
# Do not take over an unrelated process/port.
for port in "$UC_PORT" "${VHIN_OMNI_PORT:-16767}" "${VHIN_API_PORT:-8000}"; do
  "$PY" - "$port" <<'PY'
import socket,sys
with socket.socket() as s:s.bind(("127.0.0.1",int(sys.argv[1])))
PY
done
echo "Starting authorized UC demo..."
uc_started=1
bash "$DEMO" up --server-only --auth > "$VHIN_STATE/uc-up.log" 2>&1
# Explicitly sync synthetic demo wiki. Store the generated admin credential only in an ignored private file.
export VHIN_UC_ADMIN_TOKEN_FILE="$VHIN_STATE/uc-admin.token"
(cd "$UC_DEMO_DATA_DIR/home" && "$UC/bin/uc-admin-token") > "$VHIN_UC_ADMIN_TOKEN_FILE" 2>"$VHIN_STATE/token.log"
chmod 600 "$VHIN_UC_ADMIN_TOKEN_FILE"
UC_TOKEN="$(cat "$VHIN_UC_ADMIN_TOKEN_FILE")" bash "$DEMO" sync > "$VHIN_STATE/uc-sync.log" 2>&1
"$PY" - <<'PY'
from vhin.config import Config
from vhin.store import records
from vhin.profiles import ensure_default,render
cfg=Config.load();cfg.ensure();ensure_default(cfg)
for profile in records(cfg.state/"agents"):render(cfg,profile)
PY
args=()
default_bundle="$VHIN_STATE/bundles/00000000000000000000000000000001"
[[ ! -f "$default_bundle/config.yaml" ]] || args+=(--agent "$default_bundle")
echo "Starting Omnigent (telemetry disabled)..."
run_omni server --host 127.0.0.1 --port "${VHIN_OMNI_PORT:-16767}" --database-uri "sqlite:///$OMNIGENT_DATA_DIR/chat.db" --artifact-location "$OMNIGENT_DATA_DIR/artifacts" --no-open "${args[@]}" > "$VHIN_STATE/omni.log" 2>&1 &
omni_pid=$!
for _ in $(seq 1 45); do
  curl -fsS "$VHIN_OMNI_URL/v1/info" >/dev/null 2>&1 && break
  kill -0 "$omni_pid" || exit 1; sleep 1
done
curl -fsS "$VHIN_OMNI_URL/v1/info" >/dev/null
if [[ "${VHIN_ENABLE_INFERENCE:-0}" == 1 ]]; then
    echo "Starting isolated Omnigent host..."
    (cd "$VHIN_STATE/runtime-workspace"; run_omni host --server "$VHIN_OMNI_URL" --non-interactive --no-open) > "$VHIN_STATE/omni-host.log" 2>&1 &
    host_pid=$!
fi
echo "Starting Vhin API..."
"$PY" -m uvicorn vhin.main:app --host 127.0.0.1 --port "${VHIN_API_PORT:-8000}" > "$VHIN_STATE/api.log" 2>&1 &
api_pid=$!
for _ in $(seq 1 45); do
  curl -fsS "http://127.0.0.1:${VHIN_API_PORT:-8000}/api/health" >/dev/null 2>&1 && break
  kill -0 "$api_pid" || exit 1; sleep 1
done
echo "Vhin ready: http://127.0.0.1:${VHIN_API_PORT:-8000}"
if [[ $# -gt 0 ]]; then "$@"; else wait "$api_pid"; fi
