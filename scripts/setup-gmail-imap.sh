#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Gmail IMAP setup (no Chrome required)"
echo ""

if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
fi

echo "Edit $ROOT/.env:"
echo "  EMAIL_PROVIDER=gmail_imap"
echo "  DEMO_MODE=false"
echo "  GMAIL_IMAP_USER=your@gmail.com"
echo "  GMAIL_IMAP_PASSWORD=<app-password>"
echo ""
echo "Gmail requires an App Password (not your normal login password):"
echo "  Google Account → Security → 2-Step Verification → App passwords"
echo "  https://myaccount.google.com/apppasswords"
echo ""
echo "Enable IMAP in Gmail:"
echo "  Settings → See all settings → Forwarding and POP/IMAP → Enable IMAP"
echo ""

echo "Test:"
echo "  cd $ROOT && source .venv/bin/activate"
echo "  contactus health"
echo "  contactus watch --max 3"
echo ""

echo "Switch OpenClaw cron to IMAP watcher:"
echo "  openclaw cron edit d5341faf-76e1-48ec-b657-3d82133436b2 \\"
echo "    --command \"$ROOT/scripts/gmail-imap-watch.sh\" \\"
echo "    --description \"Gmail IMAP watch via contactus (never send)\""
