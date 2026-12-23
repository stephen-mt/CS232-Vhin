#!/usr/bin/env bash
# Download public pinned release/artifacts, validate SHA-256; no payment/login.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .local/llama.cpp .local/models
binary=.local/llama.cpp/archive.tar.gz
model=.local/models/qwen3-4b-instruct-2507-q4_k_m.gguf
if [[ ! -f "$binary" ]]; then
  curl -fL --retry 2 'https://github.com/ggml-org/llama.cpp/releases/download/b13647/llama-b13647-bin-ubuntu-x64.tar.gz' -o "$binary.partial"
  mv "$binary.partial" "$binary"
fi
echo "91618a9732a0d50d06b08a7ba666b92a1592cbe8a8b74d2614b6d80b02ee0ab8  $binary" | sha256sum -c
tar -xzf "$binary" -C .local/llama.cpp
if [[ ! -f "$model" ]]; then
  curl -fL --retry 2 'https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf' -o "$model.partial"
  mv "$model.partial" "$model"
fi
echo "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597  $model" | sha256sum -c
