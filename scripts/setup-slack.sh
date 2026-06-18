#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
==> Slack channel setup

The Slack channel is OFF until SLACK_ENABLED=true and SLACK_BOT_TOKEN are set.

1. Create a Slack app:  https://api.slack.com/apps  ->  "Create New App" (from scratch)

2. OAuth & Permissions -> Bot Token Scopes, add:
     channels:history   groups:history   im:history
     chat:write         users:read

3. Install the app to your workspace, then copy the Bot User OAuth Token (xoxb-...).

4. Invite the bot to each channel you want watched:  /invite @your-bot

5. Set in .env:
     SLACK_ENABLED=true
     SLACK_BOT_TOKEN=xoxb-...
     SLACK_CHANNELS=C0123,C0456     # comma-separated channel IDs; empty = the bot's DMs
     SLACK_REVIEW_CHANNEL=C0789     # where draft notifications are posted

6. Verify and run:
     contactus health
     contactus watch --max 3
     contactus drafts list
     contactus drafts send <draft_id>

Slack is polled by `contactus watch` (cron-friendly) — no public URL needed.
EOF
