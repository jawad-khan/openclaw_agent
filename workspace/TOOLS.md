# TOOLS.md — Local notes

## CLI

Install: `pip install -e .` from project root.

| Command | Purpose |
|---------|---------|
| `contactus health` | Check Ollama |
| `contactus poll --json` | Fetch new messages |
| `contactus triage --json` | Full pipeline |
| `contactus approve-preview <file>` | Format drafts for approval |
| `contactus kb ingest --sources kb/sources.json` | Build KB |
| `contactus audit-tail` | Recent audit events |

## Environment

Copy `.env.example` → `.env`. Key vars: `OLLAMA_MODEL`, `DEMO_MODE`, `AIRTABLE_*`.

## Himalaya (production email)

```bash
brew install himalaya
himalaya account configure
```

Set `CONTACTUS_EMAIL_ACCOUNT` to the Himalaya account name.

## OpenClaw agent

Register with `scripts/install-agent.sh`. Uses Ollama as LLM provider.
