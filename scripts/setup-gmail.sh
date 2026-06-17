#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Gmail + OpenClaw setup for contact-us triage"
echo ""

if ! command -v gog >/dev/null; then
  echo "Installing gog (Google Workspace CLI)..."
  brew install gogcli
fi

echo "gog version: $(gog --version)"
echo ""

if [ ! -f "$HOME/.config/gogcli/credentials.json" ] && \
   [ ! -f "$HOME/Library/Application Support/gogcli/credentials.json" ]; then
  echo "Step 1 — Google OAuth client credentials"
  echo "  1. Create a Google Cloud OAuth client (Desktop app)"
  echo "  2. Download client_secret.json"
  echo "  3. Run: gog auth credentials /path/to/client_secret.json"
  echo ""
fi

echo "Step 2 — Authorize Gmail"
echo "  gog auth add you@gmail.com --services gmail"
echo "  export GOG_ACCOUNT=you@gmail.com"
echo ""

echo "Step 3 — Configure .env"
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
fi
echo "  Edit $ROOT/.env:"
echo "    EMAIL_PROVIDER=gmail"
echo "    DEMO_MODE=false"
echo "    GOG_ACCOUNT=you@gmail.com"
echo ""

echo "Step 4 — Test"
echo "  cd $ROOT && source .venv/bin/activate"
echo "  contactus health"
echo "  contactus triage --json"
echo ""

echo "Step 5 — OpenClaw (pick one)"
echo ""
echo "  A) Poll every 5 min (simple): merge config/openclaw.agent.json, set hooks.gmail.account,"
echo "     enable cron job gmail-draft-replies, restart gateway."
echo ""
echo "  B) Real-time push (advanced):"
echo "     openclaw webhooks gmail setup --account you@gmail.com"
echo "     openclaw daemon restart"
echo ""
echo "Drafts appear in Gmail → Drafts. Review and send manually."
