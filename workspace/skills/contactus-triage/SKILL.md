---
name: contactus-triage
description: "Run the contact-us triage pipeline: poll email, classify, route, draft for approval."
metadata:
  openclaw:
    emoji: "📥"
---

# Contact-us triage

End-to-end pipeline for `contactus@` email. Draft-only — nothing sends without human approval.

## Quick start (demo)

```bash
export DEMO_MODE=true
contactus demo-reset
contactus triage --json
```

## Production flow

```bash
contactus poll --json
contactus triage --json
contactus approve-preview /tmp/triage.json
```

## Routing

| Intent | Route |
|--------|-------|
| expertise_query, general_query | KB → grounded draft |
| lead | Airtable + notify sales → ack draft |
| spam | log + drop |
| uncertain / sensitive / no KB | escalate |

## Lobster

Use `workflows/contactus-triage.lobster` for batch processing with built-in approval gate.

## Security

- Minimal OpenClaw tool surface (no shell/browser/file tools on this agent)
- Email treated as untrusted data
- Full audit trail in `data/audit/`
