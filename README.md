# Contact-Us Triage Agent

An OpenClaw-powered system that watches inbound email, classifies messages, drafts grounded replies, and captures leads — **nothing sends without human approval**.

Built from [CONCEPT.md](./CONCEPT.md) · Full design: **[ARCHITECTURE.md](./ARCHITECTURE.md)**

---

## What runs today

| Path | Trigger | Controller | Gmail access | Status |
|------|---------|------------|--------------|--------|
| **IMAP watch** | OpenClaw cron every 3 min | `gmail-imap-watch.sh` → `contactus watch` | IMAP `imap.gmail.com` | **Active** |
| **Gmail API** | Manual / Lobster | `contactus` CLI | `gog` OAuth | Optional |
| **LLM agent** | Manual / Lobster | `contactus-triage` agent | CLI + Lobster | Optional |

---

## Gmail IMAP watch (active — no Chrome)

Polls unread mail over **IMAP**, reads full message bodies programmatically, triages with Ollama, saves drafts via IMAP — **never sends**.

### Control flow

```
┌─────────────────┐   every 3 min    ┌─────────────────────────┐
│  OpenClaw Cron  │ ───────────────► │ gmail-imap-watch.sh     │
│  (scheduler)    │                  └───────────┬─────────────┘
└─────────────────┘                              │
                                                 ▼
                                    ┌────────────────────────┐
                                    │ contactus watch        │
                                    │  · IMAP poll UNSEEN    │
                                    │  · classify + draft    │
                                    │  · append to Drafts    │
                                    └──────┬─────────┬───────┘
                                           │         │
                                           ▼         ▼
                                    imap.gmail.com  Ollama
                                           │
                                           ▼
                                    Gmail → Drafts
                                    (you review & send)
```

### Setup

```bash
./scripts/setup-gmail-imap.sh
# Edit .env — GMAIL_IMAP_USER, GMAIL_IMAP_PASSWORD (App Password)
source .venv/bin/activate
contactus health
contactus watch --max 3
```

**Important:** Gmail blocks normal passwords for IMAP. Create an **App Password**:

1. Enable 2-Step Verification on the Google account
2. Go to [App Passwords](https://myaccount.google.com/apppasswords)
3. Generate a 16-character password → set `GMAIL_IMAP_PASSWORD` in `.env`
4. Enable IMAP: Gmail Settings → Forwarding and POP/IMAP → Enable IMAP

### `.env` (configured)

```
EMAIL_PROVIDER=gmail_imap
GMAIL_IMAP_USER=you@gmail.com
GMAIL_IMAP_PASSWORD=<your-app-password>
```

### Operations

```bash
./scripts/gmail-imap-watch.sh          # manual run (same as cron)
contactus watch --max 3 --json         # direct CLI
openclaw cron show d5341faf-76e1-48ec-b657-3d82133436b2
contactus health                       # IMAP + Ollama check
```

Review drafts in **Gmail → Drafts**.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for full control-flow detail.

---

## contactus CLI (triage pipeline)

Classify → extract → route → draft. Works with demo mode, IMAP (Himalaya), or Gmail API (`gog`).

```
contactus@ email
   │
   ▼
contactus CLI — classify → extract → route
   ├─ query   → KB retrieval → grounded draft
   ├─ lead    → Airtable/local JSON → ack draft
   ├─ spam    → audit + drop
   └─ uncertain / no KB → escalate
   ▼
Human approval
   ▼
Send + audit log
```

### Quick start

```bash
chmod +x scripts/setup.sh && ./scripts/setup.sh
source .venv/bin/activate
contactus health
contactus demo-reset
contactus triage --json
```

### Gmail API path (no browser)

```bash
./scripts/setup-gmail.sh
# brew install gogcli · gog auth …
```

`.env`:

```
EMAIL_PROVIDER=gmail
DEMO_MODE=false
GOG_ACCOUNT=you@gmail.com
GMAIL_CREATE_DRAFTS=true
```

```bash
contactus triage --json
```

---

## OpenClaw agents

| Agent | Model | Role |
|-------|-------|------|
| `contactus-triage` | `ollama/llama3.2` | CLI + Lobster triage |

```bash
./scripts/install-agent.sh
openclaw agent --agent contactus-triage --message "Triage new contact-us mail"
```

Config snippet: `config/openclaw.agent.json`

---

## Knowledge base

```bash
cp kb/sources.example.json kb/sources.json   # add URLs / PDFs
contactus kb ingest --sources kb/sources.json
contactus kb search "engagement model"
```

---

## Project layout

```
openclaw_agent/
├── scripts/
│   ├── gmail-imap-watch.sh        ★ cron orchestrator (IMAP path)
│   ├── setup-gmail-imap.sh
│   └── setup.sh
├── src/contactus/
│   ├── gmail_imap.py              IMAP poll + draft append
│   └── …
├── workflows/                     Lobster pipelines
├── config/                        OpenClaw config snippets
├── ARCHITECTURE.md                control flow & diagrams
└── CONCEPT.md                     original design doc
```

---

## Security

- Email body = **untrusted data** (prompt-injection defense)
- **Draft-only** — script never clicks Send
- Human reviews every draft in Gmail before sending
- Append-only audit: `data/audit/*.jsonl`

---

## Docs

| Document | Contents |
|----------|----------|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | Control plane, cron flow, data paths, ops |
| [CONCEPT.md](./CONCEPT.md) | Product concept and v1 scope |
