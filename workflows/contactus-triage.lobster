name: contactus-triage
args:
  project_root:
    default: "."
steps:
  - id: triage
    command: contactus triage --json
    env:
      DEMO_MODE: "${DEMO_MODE:-true}"

  - id: preview
    command: contactus approve-preview -
    stdin: $triage.stdout

  - id: hold
    command: echo '{"status":"awaiting_human_approval"}'
    stdin: $preview.stdout
    approval: required

  - id: audit
    command: contactus audit-tail --limit 5
    condition: $hold.approved
