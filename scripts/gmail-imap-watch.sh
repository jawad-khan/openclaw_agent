#!/usr/bin/env bash
# Poll Gmail via IMAP, triage with Ollama, save drafts (never send).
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

echo "[gmail-imap-watch] Polling unread (max=$MAX) via IMAP…"
"$VENV" watch --max "$MAX" --json
