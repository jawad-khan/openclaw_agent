---
name: contactus-gmail
description: "Gmail intake and draft replies via gog — poll inbox, triage, create Gmail drafts."
metadata:
  openclaw:
    emoji: "📧"
---

# Contact-us Gmail

Connect Gmail to the triage pipeline. Each new inbox message gets a **Gmail draft reply** (never auto-sent).

## Setup

```bash
./scripts/setup-gmail.sh
```

Requires `gog` (`brew install gogcli`) and OAuth:

```bash
gog auth credentials ~/Downloads/client_secret.json
gog auth add you@gmail.com --services gmail
export GOG_ACCOUNT=you@gmail.com
```

Set in `.env`:

```
EMAIL_PROVIDER=gmail
DEMO_MODE=false
GOG_ACCOUNT=you@gmail.com
GMAIL_CREATE_DRAFTS=true
GMAIL_DRAFT_ESCALATIONS=true
```

## Process mail

```bash
contactus triage --json          # poll unread inbox + draft replies
contactus triage --gmail-id ID   # one message (Gmail push hooks)
```

Drafts are saved to **Gmail → Drafts** via `gog gmail drafts create`.

## OpenClaw automation

**Cron (every 5 min):** enable `gmail-draft-replies` in `config/openclaw.agent.json`.

**Real-time:** `openclaw webhooks gmail setup --account you@gmail.com`

Agent runs lobster workflow `workflows/gmail-triage.lobster`.

## Behavior

| Mail type | Gmail draft |
|-----------|-------------|
| Query / lead | LLM-grounded reply or ack |
| Escalated | Short "reviewing with team" draft |
| Spam | No draft |

Human reviews every draft before sending.
