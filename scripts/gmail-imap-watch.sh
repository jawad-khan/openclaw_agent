#!/usr/bin/env bash
# Poll every configured pollable channel (Gmail IMAP, Slack), triage with Ollama,
# and queue drafts for review (never send). WhatsApp arrives via `contactus serve`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# contactus loads .env via pydantic — do not `source .env` here (breaks on spaced App Passwords)

MAX="${GMAIL_WATCH_MAX:-3}"
VENV="$ROOT/.venv/bin/contactus"

if [[ ! -x "$VENV" ]]; then
  echo "[gmail-imap-watch] contactus not installed. Run: ./scripts/setup.sh" >&2
  exit 1
fi

echo "[watch] Polling configured channels (max=$MAX per channel)…"
"$VENV" watch --max "$MAX" --json
