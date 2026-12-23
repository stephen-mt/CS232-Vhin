#!/usr/bin/env bash
# Pinned llama.cpp CPU service; no cloud API or ambient credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
SERVER="$ROOT/.local/llama.cpp/llama-b13647/llama-server"
MODEL="$ROOT/.local/models/qwen3-4b-instruct-2507-q4_k_m.gguf"
[[ -x "$SERVER" && -f "$MODEL" ]] || { echo "Install pinned local model first: bash scripts/install_local_model.sh" >&2; exit 2; }
export VHIN_MODEL="qwen3-4b-instruct-2507"
export VHIN_PROVIDER="vhin-local"
export VHIN_LOCAL_MODEL_URL="http://127.0.0.1:18090/v1"
mkdir -p "$ROOT/.local/llama-state"
umask 077
export VHIN_LOCAL_KEY_FILE="$ROOT/.local/llama-state/key-$$"
python3 -c 'import secrets;print(secrets.token_hex(32))' > "$VHIN_LOCAL_KEY_FILE"
pid=""
cleanup(){ if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi; rm -f "$VHIN_LOCAL_KEY_FILE"; }
trap cleanup EXIT
trap 'exit 130' INT TERM
python3 - <<'PY'
import socket
with socket.socket() as s:s.bind(("127.0.0.1",18090))
PY
"$SERVER" -m "$MODEL" -c 16384 -t "${VHIN_LOCAL_THREADS:-6}" -np 1 --jinja --alias "$VHIN_MODEL" --host 127.0.0.1 --port 18090 --no-webui --api-key-file "$VHIN_LOCAL_KEY_FILE" > "$ROOT/.local/llama-state/server.log" 2>&1 &
pid=$!
for _ in $(seq 1 90); do
  curl -fsS http://127.0.0.1:18090/health >/dev/null 2>&1 && break
  kill -0 "$pid" || exit 1
  sleep 1
done
curl -fsS http://127.0.0.1:18090/health >/dev/null
echo "Local model ready (CPU, authenticated loopback)."
if [[ $# -gt 0 ]]; then "$@"; else wait "$pid"; fi
