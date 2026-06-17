---
name: contactus-info-layer
description: "Information layer for leads and interactions — Airtable or local JSON, notify sales."
metadata:
  openclaw:
    emoji: "🗂️"
---

# Contact-us information layer

Clean interface — swap Airtable for a real CRM later without changing the agent.

## Functions

| Function | CLI equivalent |
|----------|----------------|
| find_or_create_contact | inside `contactus triage` lead path |
| create_lead | inside `contactus triage` lead path |
| log_interaction | inside `contactus triage` lead path |
| notify_sales | webhook or `data/notifications.jsonl` |

## Airtable setup

1. Create base with **Leads** and **Interactions** tables
2. Set in `.env`:

```
AIRTABLE_API_KEY=pat...
AIRTABLE_BASE_ID=app...
AIRTABLE_LEADS_TABLE=Leads
AIRTABLE_INTERACTIONS_TABLE=Interactions
```

## Local fallback

Without Airtable credentials, records go to `data/leads.json` and `data/interactions.jsonl`.

## Lead lifecycle (agent-owned)

`New → Extracted → Acknowledged (draft approved/sent) → Handed off to sales`

Dedup: same sender updates existing contact, not duplicate lead.

## Notify sales

Set `NOTIFY_WEBHOOK_URL` for Slack/Teams webhook. Fallback: `data/notifications.jsonl`.
