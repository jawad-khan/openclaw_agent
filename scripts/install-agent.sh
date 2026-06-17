#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="$ROOT/config/openclaw.agent.json"

if ! command -v openclaw >/dev/null; then
  echo "openclaw CLI not found — install OpenClaw first" >&2
  exit 1
fi

echo "==> Registering contactus-triage agent with OpenClaw"
echo ""
echo "Merge the following into ~/.openclaw/openclaw.json (or use openclaw agents add):"
echo ""
cat "$CONFIG"
echo ""
echo "Workspace: $ROOT/workspace"
echo "Skills:    $ROOT/workspace/skills"
echo ""
echo "After merging config, restart the gateway:"
echo "  openclaw daemon restart"
echo ""
echo "Test the agent:"
echo "  openclaw agent --agent contactus-triage --message 'Run demo triage and summarize results'"
