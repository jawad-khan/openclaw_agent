# USER.md

## Operator

Internal team running the contact-us triage agent.

## Inbox

- Channel: `contactus@` (office email)
- v1: read-only intake; send only via human-approved drafts

## Preferences

- Draft-for-approval on every reply
- Escalate rather than guess
- Audit everything

## KB sources

Configure in `kb/sources.json` — website URLs and PDF paths. Re-ingest when content changes.

## CRM / recording

v1: Airtable (recommended) or local JSON fallback. Set `AIRTABLE_*` in `.env` when ready.
