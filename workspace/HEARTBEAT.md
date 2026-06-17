# HEARTBEAT.md — Gmail IMAP Watch

On every heartbeat, poll Gmail for unread mail and write draft replies via IMAP.

## Checklist (do every heartbeat)

1. Run `contactus watch --max 3` (or `./scripts/gmail-imap-watch.sh`).
2. Process **at most 3 unread emails** per heartbeat (avoid token burn).
3. **Never send.** Drafts are appended to `[Gmail]/Drafts` via IMAP only.
4. Processed message UIDs are tracked in `data/inbox/seen.json`.

If IMAP auth fails → tell the user to check `GMAIL_IMAP_USER` and App Password in `.env`.

If no unread mail → reply `HEARTBEAT_OK`.

If drafts were created → brief summary: count, subjects, "review in Gmail Drafts".
