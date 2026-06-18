# Contact-Us Triage Agent

An OpenClaw-powered system that watches inbound messages across **Gmail, Slack, and WhatsApp**, classifies them, drafts grounded replies, and captures leads — **nothing sends without human approval**.

Built from [CONCEPT.md](./CONCEPT.md) · Full design: **[ARCHITECTURE.md](./ARCHITECTURE.md)**

---

## Channels

Each channel self-activates **only when its env vars are set** — an unconfigured channel is simply inactive. The triage core (`classify → route → draft`) is shared across all of them.

| Channel | Intake | Reply delivery | Enabled by |
|---------|--------|----------------|------------|
| **Gmail** | IMAP poll (`contactus watch`, cron) | Native Gmail draft + review queue | `EMAIL_PROVIDER=gmail_imap` + IMAP creds |
| **Slack** | `conversations.history` poll (`contactus watch`, cron) | Review queue → `contactus drafts send` | `SLACK_ENABLED=true` + `SLACK_BOT_TOKEN` |
| **WhatsApp** | Webhook (`contactus serve`) | Review queue → `contactus drafts send` | `WHATSAPP_ENABLED=true` + token + phone id |

All prepared replies are written to a **local review queue** (`data/drafts/<channel>/<id>.json`) as the source of truth, plus an optional notification to a review destination. Approve and send with `contactus drafts send <id>` (Gmail is reviewed/sent from the Gmail UI).

```bash
contactus health                 # shows which channels are active + healthy
contactus watch --max 3          # poll Gmail + Slack, queue drafts
contactus serve --port 8080      # WhatsApp webhook (needs the [serve] extra)
contactus drafts list            # review queued drafts
contactus drafts send <id>       # approve + deliver (Slack/WhatsApp)
contactus drafts discard <id>
```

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

## Slack channel (polled)

Watches Slack conversations the bot can see, triages, and queues drafts. Replies post via `chat.postMessage` only when you approve.

```bash
./scripts/setup-slack.sh        # prints the exact app + scope steps
# Set SLACK_ENABLED=true, SLACK_BOT_TOKEN, SLACK_CHANNELS, SLACK_REVIEW_CHANNEL in .env
contactus health                # slack -> ok: true
contactus watch --max 3         # polls Gmail + Slack
contactus drafts list
contactus drafts send <id>      # posts the approved reply (threaded)
```

Scopes: `channels:history`, `groups:history`, `im:history`, `chat:write`, `users:read`. Invite the bot to each channel you want watched. Polled by `contactus watch` — no public URL needed.

---

## WhatsApp channel (webhook)

WhatsApp Cloud API delivers inbound messages by **webhook** (it cannot be polled), so run the lightweight server and point the Cloud API webhook at it.

```bash
pip install -e ".[serve]"
./scripts/setup-whatsapp.sh     # prints the Meta app + webhook steps
# Set WHATSAPP_ENABLED=true, WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID,
#     WHATSAPP_VERIFY_TOKEN, WHATSAPP_REVIEW_RECIPIENT in .env
contactus serve --port 8080
# Expose publicly (cloudflared/ngrok) and register https://<host>/webhook/whatsapp
contactus drafts list
contactus drafts send <id>      # sends via Graph API
```

Inbound messages are triaged on receipt and queued to `data/drafts/whatsapp/`; nothing sends until you approve.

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
│   ├── gmail-imap-watch.sh        ★ cron orchestrator (polls all channels)
│   ├── setup-gmail-imap.sh
│   ├── setup-slack.sh
│   ├── setup-whatsapp.sh
│   └── setup.sh
├── src/contactus/
│   ├── channels/                  channel adapters (env-gated)
│   │   ├── base.py                Channel base + registry contract
│   │   ├── registry.py            active_channels() / pollable_channels()
│   │   ├── gmail.py               IMAP poll + native Gmail draft
│   │   ├── slack.py               conversations.history poll + postMessage
│   │   └── whatsapp.py            webhook parse + Graph API send
│   ├── review.py                  local draft review queue (deliver/list/send)
│   ├── server.py                  WhatsApp webhook (FastAPI, [serve] extra)
│   ├── triage.py                  classify → route → draft (channel-agnostic)
│   ├── gmail_imap.py              IMAP poll + draft append
│   └── …
├── workflows/                     Lobster pipelines
├── config/                        OpenClaw config snippets
├── ARCHITECTURE.md                control flow & diagrams
└── CONCEPT.md                     original design doc
```

---

## Security

- Inbound message body = **untrusted data** (prompt-injection defense), every channel
- **Draft-only** — nothing sends without `contactus drafts send` (or a manual Gmail send)
- All prepared replies land in the local review queue first (`data/drafts/<channel>/`)
- Append-only audit: `data/audit/*.jsonl`
- WhatsApp webhook optionally verifies `X-Hub-Signature-256` via `WHATSAPP_APP_SECRET`

---

## Docs

| Document | Contents |
|----------|----------|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | Control plane, cron flow, data paths, ops |
| [CONCEPT.md](./CONCEPT.md) | Product concept and v1 scope |
