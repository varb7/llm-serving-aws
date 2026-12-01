#!/usr/bin/env bash
# Start (or restart) the llama.cpp server with a quantized Qwen3.5-4B on an Ubuntu 24.04 VM.
#
# Input  : env LLM_API_KEY (required)
#          optional env: MODEL, CTX, THREADS, HOST_PORT, CACHE_DIR
# Output : Docker container "llm" serving an OpenAI-compatible API on :$HOST_PORT
# Flow   : validate env -> create cache dir -> remove old container -> docker run
#          (on first start llama-server downloads MODEL from Hugging Face into CACHE_DIR)
set -euo pipefail

: "${LLM_API_KEY:?Set LLM_API_KEY first, e.g.  export LLM_API_KEY=\$(openssl rand -hex 24)}"

MODEL="${MODEL:-unsloth/Qwen3.5-4B-GGUF:Q4_K_M}"
CTX="${CTX:-16384}"            # total context window (tokens)
THREADS="${THREADS:-2}"        # set to the number of vCPUs
HOST_PORT="${HOST_PORT:-8000}" # port exposed on the VM
CACHE_DIR="${CACHE_DIR:-/opt/models}"

sudo mkdir -p "$CACHE_DIR"
sudo docker rm -f llm >/dev/null 2>&1 || true

# --jinja : use the model's own chat template, required for tool calling
# -hf     : download the model from Hugging Face if it is not in the cache yet
sudo docker run -d --name llm --restart unless-stopped \
  -p "${HOST_PORT}:8080" \
  -v "${CACHE_DIR}:/root/.cache/huggingface" \
  ghcr.io/ggml-org/llama.cpp:server \
  -hf "$MODEL" \
  --host 0.0.0.0 --port 8080 \
  --jinja -c "$CTX" -t "$THREADS" \
  --alias qwen3.5-4b \
  --api-key "$LLM_API_KEY"

echo "Started. Follow startup (Ctrl+C leaves the container running):  sudo docker logs -f llm"
echo "Ready when the log shows: server is listening"
