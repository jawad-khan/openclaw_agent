name: gmail-triage
steps:
  - id: triage
    command: /Users/apple/workspsce/openclaw_agent/.venv/bin/contactus triage --json
    env:
      EMAIL_PROVIDER: gmail
      DEMO_MODE: "false"
      GMAIL_CREATE_DRAFTS: "true"
      GMAIL_DRAFT_ESCALATIONS: "true"

  - id: summary
    command: contactus audit-tail --limit 10
    condition: $triage.approved != false
