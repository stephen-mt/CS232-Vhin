#!/usr/bin/env bash
set -euo pipefail
cd /app
umask 077
key=/run/vhin-model/key
# A persistent private key shared read-only with the app, never put in image
# layers, command-line args, environment exports, Compose files or logs.
if [[ ! -s "$key" ]]; then
  tmp=$(mktemp /run/vhin-model/key.XXXXXX)
  openssl rand -hex 32 > "$tmp"
  mv "$tmp" "$key"
fi
exec .local/llama.cpp/llama-b13647/llama-server \
  -m .local/models/qwen3-4b-instruct-2507-q4_k_m.gguf \
  -c 16384 -t "${VHIN_LOCAL_THREADS:-6}" -np 1 --jinja \
  --alias qwen3-4b-instruct-2507 --host 0.0.0.0 --port 18090 \
  --no-webui --api-key-file "$key"
