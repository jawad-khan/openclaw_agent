#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> Setting up contact-us triage agent"

if command -v python3.13 >/dev/null; then
  PYTHON=python3.13
elif command -v python3.12 >/dev/null; then
  PYTHON=python3.12
elif command -v python3.11 >/dev/null; then
  PYTHON=python3.11
else
  PYTHON=python3
fi

if ! command -v "$PYTHON" >/dev/null; then
  echo "python3 is required" >&2
  exit 1
fi

if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

pip install -e . -q

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

echo ""
echo "Pull Ollama models (if ollama is available):"
if command -v ollama >/dev/null; then
  ollama pull "${OLLAMA_MODEL:-llama3.2}" || true
  ollama pull "${OLLAMA_EMBED_MODEL:-nomic-embed-text}" || true
else
  echo "  ollama not found — install from https://ollama.com"
fi

echo ""
echo "Setup complete. Try:"
echo "  source .venv/bin/activate"
echo "  contactus health"
echo "  contactus demo-reset && contactus triage --json"
