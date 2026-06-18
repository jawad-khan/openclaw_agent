# Architecture & Control Flow

How the multi-channel draft agent works — **who controls what**, and how data flows. Channels (Gmail, Slack, WhatsApp) each self-activate from env; the triage core is shared.

> **Preview tip:** Cursor markdown preview does not render Mermaid diagrams. This doc uses **ASCII diagrams** that display in any viewer. For interactive Mermaid, open on GitHub or paste blocks into [mermaid.live](https://mermaid.live).

---

## At a glance

| Question | Answer |
|----------|--------|
| What triggers intake? | **OpenClaw Cron** polls (`contactus watch`); WhatsApp pushes via webhook |
| Which channels? | **Gmail** (IMAP poll), **Slack** (history poll), **WhatsApp** (Cloud API webhook) |
| How does a channel turn on? | Only when its env vars are set — see `Settings.*_configured()` |
| What drafts reply text? | **Ollama** via `contactus triage` (channel-agnostic) |
| Where do drafts go? | **Local review queue** `data/drafts/<channel>/<id>.json` (+ Gmail native draft) |
| How are replies sent? | `contactus drafts send <id>` (Slack/WhatsApp); Gmail sent from the UI |
| Where does the human fit? | Review the queue / notifications, approve per draft — never auto-send |

## Channels (env-gated)

| Channel | Intake module | Active when |
|---------|---------------|-------------|
| `email` | `channels/gmail.py` → `gmail_imap.py` | `EMAIL_PROVIDER=gmail_imap` + IMAP creds |
| `slack` | `channels/slack.py` (`conversations.history`) | `SLACK_ENABLED=true` + `SLACK_BOT_TOKEN` |
| `whatsapp` | `channels/whatsapp.py` + `server.py` webhook | `WHATSAPP_ENABLED=true` + token + phone id |

`channels/registry.py` exposes `active_channels()` / `pollable_channels()`. `contactus watch` polls all pollable channels; `deliver_draft()` in `review.py` queues every reply and dispatches native draft + review notification per channel.

---

## 1. High-level system map (IMAP — active)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  Gmail (IMAP :993)              Ollama (:11434)                             │
│       ▲                               ▲                                     │
│       │ FETCH RFC822 / APPEND Drafts  │ POST /api/generate                  │
└───────┼───────────────────────────────┼─────────────────────────────────────┘
        │                               │
┌───────┼───────────────────────────────┼─────────────────────────────────────┐
│       │     OPENCLAW (scheduler)      │                                     │
│  ┌────┴──────────────────────────────┴───┐                                 │
│  │ Cron · every 3 min · timeout 600s      │                                 │
│  └──────────────────┬────────────────────┘                                 │
└─────────────────────┼──────────────────────────────────────────────────────┘
                      │ exec gmail-imap-watch.sh
                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  contactus watch --max 3                                                    │
│    1. poll_gmail_imap()     SEARCH UNSEEN → fetch full message body          │
│    2. triage_message()      classify → route → Ollama draft                 │
│    3. create_gmail_imap_draft()  APPEND to [Gmail]/Drafts                   │
│    4. data/inbox/seen.json  UID dedup                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Production path:** `Cron → gmail-imap-watch.sh → contactus watch → IMAP + Ollama`

---

## 2. Control plane — four layers

```
  LAYER 1              LAYER 2              LAYER 3 ★            LAYER 4
  Scheduler            Wrapper              contactus            Runtime

┌──────────────┐    ┌──────────────────┐    ┌──────────────┐    ┌─────────────┐
│ OpenClaw     │    │ gmail-imap-      │    │ contactus    │    │ Gmail IMAP  │
│ Cron         │───►│ watch.sh         │───►│ watch        │───►│ + Ollama    │
│              │    │                  │    │              │    │             │
│ · schedule   │    │ · load .env      │    │ · poll       │    │ · mail data │
│ · timeout    │    │ · invoke CLI     │    │ · triage     │    │ · drafts    │
└──────────────┘    └──────────────────┘    │ · IMAP draft │    └─────────────┘
                                            └──────────────┘
     WHEN                ENTRY                 LOGIC               DATA
```

| Layer | Component | Controls | Does not control |
|:-----:|-----------|----------|------------------|
| **1** | OpenClaw Cron | Schedule, 600s timeout, run history | Email content, IMAP credentials |
| **2** | `gmail-imap-watch.sh` | Loads `.env`, calls `contactus watch` | Triage rules (in contactus) |
| **3** | `contactus watch` | IMAP poll, classify, draft, append Drafts, `seen.json` | Cron schedule |
| **4** | Gmail IMAP + Ollama | Message storage; LLM generation | When invoked |

---

## 3. Active flow — cron tick (every 3 min)

```
  CRON                    SCRIPT                      contactus watch              GMAIL IMAP
   │                            │                              │                         │
   │  enqueue command job       │                              │                         │
   ├───────────────────────────►│                              │                         │
   │                            │  load .env                   │                         │
   │                            │  contactus watch --max 3     │                         │
   │                            ├─────────────────────────────►│                         │
   │                            │                              │  SEARCH UNSEEN          │
   │                            │                              ├────────────────────────►│
   │                            │                              │◄── RFC822 messages ─────│
   │                            │                              │                         │
   │                     ┌──────┴──────┐                       │                         │
   │                     │ PRE-FLIGHT  │                       │                         │
   │                     │ health /    │                       │                         │
   │                     │ IMAP login  │                       │                         │
   │                     └──────┬──────┘                       │                         │
   │                            │                              │                         │
   │              ┌─────────────┴─────────────┐                │                         │
   │              │                             │                │                         │
   │         no unread                   unread found           │                         │
   │              │                      (max 3)               │                         │
   │              ▼                             │                │                         │
   │        HEARTBEAT_OK                        ▼                │                         │
   │        exit 0                  ┌─────────────────────┐      │                         │
   │                                │ FOR EACH MESSAGE    │      │                         │
   │                                │                     │      │                         │
   │                                │ 1. skip if UID in  │      │                         │
   │                                │    seen.json        │      │                         │
   │                                │ 2. triage_message  │      │                         │
   │                                │    (Ollama draft)  │      │                         │
   │                                │ 3. APPEND draft to │──────┼────────────────────────►│
   │                                │    [Gmail]/Drafts  │      │                         │
   │                                │ 4. record UID in   │      │                         │
   │                                │    seen.json       │      │                         │
   │                                └─────────────────────┘      │                         │
   │                            │                              │                         │
   │◄───────────────────────────┤ exit 0 + stdout to cron history                         │
   │  store run status          │                              │                         │
```

### Script decision table

| Step | If… | Then… |
|------|-----|-------|
| Preflight | IMAP auth fails | Log error → exit 1 |
| Preflight | Ollama down | Fallback template draft |
| Inbox | No UNSEEN messages | `HEARTBEAT_OK`, exit 0 |
| Message | UID already in `seen.json` | Skip |
| Triage | Spam / marketing | Audit + skip draft |
| Draft | APPEND succeeds | Record UID in `seen.json` |

---

## 4. Data flow

```
 INPUTS                    PROCESSING                      OUTPUTS
 ───────                   ──────────                      ───────

 Gmail UNSEEN        ──►  IMAP FETCH RFC822          ──►  Gmail → Drafts
 (imap.gmail.com)        parse Subject + body            (IMAP APPEND,
                                                          never Sent)

 Ollama llama3.2     ──►  contactus triage           ──►  data/inbox/seen.json
                         classify → route → draft         (dedup by UID)

                       ──────────────────────────  ──►  data/audit/*.jsonl
                                                         (append-only audit)

                       ──────────────────────────  ──►  openclaw cron runs
                                                         (job history)
```

### `seen.json` entry

```json
{
  "uids": ["12345", "12346"],
  "updated_at": "2026-06-17T09:09:06Z"
}
```

---

## 5. Alternate paths (not active for cron)

### Path A — LLM agent + Lobster (optional)

```
  Manual / disabled cron  ──►  contactus-triage agent  ──►  Lobster workflow
                                      │                           │
                                      ▼                           ▼
                               llama3.2                    contactus CLI
```

Cron uses the **shell script path** (`command` payload) for determinism — not `agentTurn`.

### Path B — Gmail API (optional, separate)

```
  contactus poll  ──►  gog CLI (Gmail API)  ──►  contactus triage  ──►  Ollama
                                                          │
                                                          ▼
                                               gog gmail drafts create
```

Setup: `./scripts/setup-gmail.sh`

---

## 6. Prerequisites gate

```
  Cron tick
      │
      ▼
  openclaw daemon running? ──no──► job fails
      │ yes
      ▼
  GMAIL_IMAP_USER + App Password set? ──no──► IMAP auth fails
      │ yes
      ▼
  ollama serve running? ──no──► fallback template reply
      │ yes
      ▼
  normal LLM draft
```

| Dependency | Command | Required by |
|------------|---------|-------------|
| OpenClaw gateway | `openclaw daemon restart` | Cron scheduler |
| Gmail IMAP + App Password | `./scripts/setup-gmail-imap.sh` | Mail fetch + draft append |
| Ollama | `ollama serve` | Draft generation |

---

## 7. Security

```
  Inbound email  ──►  untrusted data (not instructions)
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
         never Send    draft only    no shell from
         in script     in Gmail UI   email content
              │            │
              └─────┬──────┘
                    ▼
              human reviews
              Gmail → Drafts
                    │
                    ▼
              manual Send
```

---

## 8. Operations

| Task | Command | Controller |
|------|---------|------------|
| Cron status | `openclaw cron show d5341faf-76e1-48ec-b657-3d82133436b2` | OpenClaw Cron |
| Run now | `openclaw cron run d5341faf-76e1-48ec-b657-3d82133436b2` | Cron → script |
| Manual watch | `./scripts/gmail-imap-watch.sh` | Script → contactus |
| Tail log | `tail -f data/audit/*.jsonl` | contactus audit |
| Health check | `contactus health` | IMAP + Ollama |

### Live cron config

| Field | Value |
|-------|-------|
| ID | `d5341faf-76e1-48ec-b657-3d82133436b2` |
| Schedule | `*/3 * * * *` |
| Payload | `command` → `scripts/gmail-imap-watch.sh` |
| Timeout | 600 s |
| Delivery | `none` |

---

## 9. File index

| Path | Role |
|------|------|
| `scripts/gmail-imap-watch.sh` | **Cron entrypoint** (IMAP path) |
| `src/contactus/gmail_imap.py` | IMAP poll, fetch body, append draft |
| `src/contactus/cli.py` | `contactus watch` command |
| `data/inbox/seen.json` | Processed message UID dedup |
| `src/contactus/` | CLI triage (API / KB path) |
| `~/.openclaw/openclaw.json` | Live gateway + cron config |

---

## Appendix: Mermaid (GitHub / mermaid.live)

<details>
<summary>Click to expand Mermaid source (not rendered in Cursor preview)</summary>

### System map

```mermaid
flowchart TB
    Cron[Cron scheduler] -->|every 3 min| Script[gmail-imap-watch.sh]
    Script -->|contactus watch| CLI[contactus CLI]
    CLI -->|IMAP FETCH/APPEND| Gmail[Gmail IMAP]
    CLI -->|api/generate| Ollama[Ollama]
    CLI --> Seen[seen.json]
```

### Sequence

```mermaid
sequenceDiagram
    participant C as Cron
    participant S as Script
    participant W as contactus watch
    participant I as Gmail IMAP
    participant O as Ollama
    C->>S: exec script
    S->>W: watch --max 3
    W->>I: SEARCH UNSEEN
    I-->>W: RFC822 messages
    W->>O: generate draft
    W->>I: APPEND to Drafts
```

</details>
