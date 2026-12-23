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
# Both variants use the same model, endpoint and context budget. CUDA uses
# explicit GPU layer offload with host KV cache for a conservative 4 GiB VRAM
# starting configuration. Do not silently fall back when CUDA was requested.
server=.local/llama.cpp/llama-b13647/llama-server
extra=()
case "${VHIN_ACCELERATOR:-cpu}" in
  cpu) ;;
  cuda)
    cuda_root="$PWD/.local/llama.cpp/cuda"
    server="$cuda_root/llama-b13647/llama-server"
    export LD_LIBRARY_PATH="$cuda_root/llama-b13647:$cuda_root/cudart-llama-b13647-bin-ubuntu-cuda-12.8-x64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    layers="${VHIN_GPU_LAYERS:-24}"
    if [[ ! "$layers" =~ ^[1-9][0-9]?$ ]] || (( layers > 36 )); then
      echo "VHIN_GPU_LAYERS must be an integer from 1 to 36" >&2
      exit 2
    fi
    # Explicit CUDA0 makes a missing/incorrect NVIDIA runtime a startup error.
    extra=(--device CUDA0 --gpu-layers "$layers" --no-kv-offload --fit off -b 512 -ub 128)
    echo "CUDA inference requested: $layers layers, KV cache in host RAM" >&2
    ;;
  *)
    echo "VHIN_ACCELERATOR must be cpu or cuda" >&2
    exit 2
    ;;
esac
exec "$server" "${extra[@]}" \
  -m .local/models/qwen3-4b-instruct-2507-q4_k_m.gguf \
  -c 16384 -t "${VHIN_LOCAL_THREADS:-6}" -np 1 --jinja \
  --alias qwen3-4b-instruct-2507 --host 0.0.0.0 --port 18090 \
  --no-webui --api-key-file "$key"
