# AI Contact-Us Triage Agent — Refined Concept (v1)

> Status: refined concept, approved to use as the reference we extend from.
> No implementation until explicitly approved.

## Vision
An internal agent that watches the company's `contactus@` inbox — the global front
door for **leads, queries, and expertise/domain questions** — and turns each email
into a *drafted* action: a grounded reply or a captured lead, ready for a human to
approve. First of its kind for us; built as a foundation to extend (more channels,
more autonomy, more skills) over time.

## Guiding principles (these make it extensible)
1. **Channel-agnostic core.** Email is v1, but every email becomes a normalized
   internal message `{channel, sender, subject, text, conversation_id}`. Adding
   WhatsApp later = a new channel adapter, not a new agent.
2. **Two clean layers under the agent:** **Knowledge base** (what we *answer from*)
   and **Information layer** (what we *look up / act on* — CRM, notify). Kept separate.
3. **Draft-only, human-in-the-loop.** Nothing leaves the system without a human
   click in v1.
4. **Least privilege.** The agent runs on a minimal OpenClaw skill allowlist — no
   shell/file/browser/Docker. Untrusted email never gets execution surface.

## Locked decisions
- **Runtime:** OpenClaw (self-hosted agent framework), locked to a minimal skill set.
- **Recording / information layer:** record to a free tool (recommended: **Airtable**
  — free tier, API, team-viewable; alternatives: Google Sheets / Notion) behind a clean
  interface; swap in a real CRM later without touching the agent.
- **LLM provider:** **Claude** for classification and drafting.
- **Autonomy:** **draft-for-approval** — nothing sends without a human click.
- **KB content source:** company **website link(s) + provided PDFs**. Quality bar:
  answers are grounded in and cited from these sources only.

## Runtime: OpenClaw
OpenClaw is the **execution layer** — it runs the workflow, dispatches skills/tools,
handles retries, the approval gate, channel I/O, and memory/audit, so we don't
hand-build that infrastructure. The design maps onto a **minimal, explicitly
allowlisted skill set**:

| Pipeline step | OpenClaw skill | Allowed to | Not allowed to |
|---------------|----------------|-----------|----------------|
| Intake | Email channel | Read `contactus@`; send only via approval gate | Auto-send |
| Classify | LLM step (Claude) | Label intent + confidence | — |
| Extract | Parser skill | Output structured JSON | — |
| Answer | KB retrieval skill | Vector search over the KB | Answer below similarity floor |
| Lead | Info-layer skill (Airtable) | Create/update lead, log interaction | Direct DB access |
| Notify | Notify-sales skill | Send internal notification | — |
| Approve | Human-in-the-loop gate | Hold drafts for human review | Send without approval |
| Record | Audit/Memory store | Append-only trace | Mutate past entries |

**Disabled — not granted to this agent:** shell, filesystem, browser automation,
Docker. Untrusted email gets **zero execution surface**. This is the core mitigation
for the OpenClaw vulnerability taxonomy (arXiv 2603.27517).

## v1 Scope — in
- **One channel:** office email (`contactus@`) via OpenClaw email channel (read only).
- **Classify** each email → `lead` / `expertise_query` / `general_query` / `spam` /
  `uncertain` (+ confidence).
- **Extract** structured entities (name, company, country, domain/industry, what
  they're asking; for leads: project type, budget, timeline).
- **Answer queries** from the knowledge base, with a cited source.
- **Capture leads** into the information layer + notify sales.
- **Draft** every reply for human approval.
- **Log** every step to an audit trail.

## v1 Scope — explicitly out (future extensions)
WhatsApp/voice channels · auto-send · multi-agent split · analytics dashboard ·
multi-language · sentiment/priority routing. *(All anticipated — see roadmap.)*

## The flow
```
contactus@ email
   |  (OpenClaw Email Channel — read only)
Classify  ->  Extract entities
   |
Router --+- expertise_query / general_query -> KB retrieval -> draft grounded answer (cited)
         +- lead                            -> create lead (info layer) + notify sales -> draft acknowledgment
         +- spam                            -> log + drop
         +- uncertain / no KB match / sensitive -> escalate to human with raw email
   |
Human Approval (draft-only)  ->  Send  ->  Audit log
```

## Knowledge base (the core asset to answer expertise/domain emails)
Content describing **what the company does**: domains/industries served · capabilities
& tech · engagement model · public proof points/case studies · company boilerplate ·
"what to expect after contacting us." Sources: website link(s) + provided PDFs.
Ingested, chunked, retrievable; answers cite the source.

**Quality bar ("make it right"):**
1. Define the question types the KB must answer (above) before ingesting.
2. Ingest website + PDFs; chunk sensibly.
3. Agent answers ONLY from the KB and cites the source; if uncovered, it says
   "checking with the team" rather than guessing.
4. Coverage check against real past `contactus@` emails to find gaps.

## Information layer
Clean functions, not direct DB access: `find_or_create_contact`, `log_interaction`,
`create_lead`, `notify_sales`. v1 records to a **free tool (recommended: Airtable;
alt: Google Sheets / Notion)** behind this interface; a real CRM swaps in later
without changing the agent.

## Security (first-class, not a footnote)
- Email body treated as **data, never instructions** (prompt-injection defense).
- Minimal skill allowlist; shell/file/browser/Docker execution surfaces disabled.
- Approval gate + full audit log as backstops.
- Reference: published security taxonomy for OpenClaw (arXiv 2603.27517).

## Production-readiness design (cross-cutting — the load-bearing parts)

### Retrieval rigor (RAG)
- Chunk by section/heading (~300–500 tokens, small overlap); each chunk tagged with
  its source (URL or PDF + section).
- v1 vector store: local (Chroma / SQLite-FAISS); same interface scales to a managed
  vector DB later.
- **Retrieval gate:** top-k (k≈4) with a **similarity floor**. Below the floor →
  "no KB match" → escalate. Do NOT answer below the floor.
- Answers are grounded only in retrieved chunks and cite them; uncovered → "checking
  with the team."
- Re-ingest on a schedule; version the KB.

### Feedback loop
- Capture every human action: original draft -> edited final -> decision
  (approve/edit/reject) -> reason.
- Yields: a growing eval set, automatic KB-gap detection (rejections tagged
  "not covered"), and data to tune prompts/thresholds.
- Track approval rate and average human-edit size over time as the quality trend.

### Observability
- One trace per email: received -> intent+confidence -> retrieved chunks+scores ->
  draft -> human action -> sent.
- Dashboards: volume by intent, escalation rate, approval rate, human-edit size,
  latency, KB hit rate, top unanswered questions.
- Alerts on escalation/error spikes; token-cost tracked per email.

### Operational definitions: confidence + approval
- LLM self-reported confidence is unreliable — derive confidence from signals we trust.
- **Two separate signals, never merged:** classification confidence (which intent)
  and retrieval confidence (KB similarity score).
- Policy, not a single number:
  - Intent unclear -> `uncertain` -> escalate.
  - Retrieval below floor -> no answer -> escalate.
  - Sensitive topics (complaint, legal, refund, security, press) -> always human.
- v1 (draft-only): confidence gates whether we draft an answer vs. escalate-without-
  draft — never whether to send. Confidence gates sending only in v2 (auto-send).
- Thresholds configurable and recorded with each decision for later tuning.

### Lead lifecycle
- States the agent owns: `New -> Extracted -> Acknowledged (draft approved/sent) ->
  Handed off to sales`. After hand-off, it's the sales team's process.
- Dedup: same sender again -> update existing lead, don't duplicate.
- Fields: contact, company, country, domain/industry, project summary, budget,
  timeline, source, received_at, status, assigned-to, conversation_id.
- Threading: a prospect's reply links back to the same lead/conversation.

## Success criteria
- On real past `contactus@` emails, drafts are good enough to approve with little
  editing.
- Never invents facts outside the KB (says "checking with the team" instead).
- Correctly routes leads vs queries vs spam; escalates rather than guessing when unsure.

## Extension roadmap (designed-for, not built yet)
| Phase | Add |
|-------|-----|
| v1 | Email triage, KB answers, lead capture, draft-only |
| v2 | WhatsApp channel · auto-send for high-confidence queries · real CRM |
| v3 | Multi-agent (classifier/sales/support) · analytics · priority routing |
| v4 | Voice notes · multi-language · sentiment |

## Open items to confirm
1. Recording tool: confirm **Airtable** (recommended) vs. Google Sheets / Notion.
2. KB inputs: provide the website link(s) + any PDFs when we build the KB.
3. Real CRM target: undecided; deferred — v1 records to the free tool above.
