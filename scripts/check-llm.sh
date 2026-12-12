#!/usr/bin/env bash
# Run before the build day: proves each free-tier key works and lists the model names it accepts.
# Usage: GROQ_API_KEY=... CEREBRAS_API_KEY=... scripts/check-llm.sh
set -uo pipefail
check() { # name base_url key model
  [ -n "$3" ] || { echo "$1: no key set, skipping"; return; }
  echo "== $1 models available to your key:"
  curl -s -m 15 -H "Authorization: Bearer $3" "$2/models" | jq -r '.data[]?.id' | head -30
  echo "== $1 test call with model $4"
  curl -s -m 30 "$2/chat/completions" -H "Authorization: Bearer $3" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$4\",\"max_completion_tokens\":300,\"messages\":[{\"role\":\"user\",\"content\":\"Say hi in five words.\"}]}" \
    | jq '{reply: .choices[0].message.content, model: .model, error: .error}'
}
check groq "${GROQ_BASE_URL:-https://api.groq.com/openai/v1}" "${GROQ_API_KEY:-}" "${GROQ_MODEL:-openai/gpt-oss-120b}"
check cerebras "${CEREBRAS_BASE_URL:-https://api.cerebras.ai/v1}" "${CEREBRAS_API_KEY:-}" "${CEREBRAS_MODEL:-gpt-oss-120b}"
check mistral "${MISTRAL_BASE_URL:-https://api.mistral.ai/v1}" "${MISTRAL_API_KEY:-}" "${MISTRAL_MODEL:-mistral-small-latest}"
check nvidia "${NVIDIA_BASE_URL:-https://integrate.api.nvidia.com/v1}" "${NVIDIA_API_KEY:-}" "${NVIDIA_MODEL:-meta/llama-3.3-70b-instruct}"
check openrouter "${OPENROUTER_BASE_URL:-https://openrouter.ai/api/v1}" "${OPENROUTER_API_KEY:-}" "${OPENROUTER_MODEL:-openrouter/free}"
