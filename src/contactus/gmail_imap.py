from __future__ import annotations

import email
import imaplib
import re
from datetime import datetime, timezone
from email.header import decode_header
from email.message import Message
from email.mime.text import MIMEText
from email.utils import formataddr, parseaddr

from contactus.config import Settings
from contactus.models import NormalizedMessage


def _decode_header_value(value: str | None) -> str:
    if not value:
        return ""
    parts: list[str] = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _extract_body(msg: Message) -> str:
    if msg.is_multipart():
        plain: list[str] = []
        html: list[str] = []
        for part in msg.walk():
            if part.get_content_disposition() == "attachment":
                continue
            ctype = part.get_content_type()
            try:
                payload = part.get_payload(decode=True)
            except Exception:
                continue
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            if ctype == "text/plain":
                plain.append(text)
            elif ctype == "text/html" and not plain:
                html.append(text)
        if plain:
            return "\n".join(plain).strip()
        if html:
            cleaned = re.sub(r"<[^>]+>", " ", html[0])
            return re.sub(r"\s+", " ", cleaned).strip()
        return ""
    try:
        payload = msg.get_payload(decode=True)
    except Exception:
        return str(msg.get_payload() or "")
    if not payload:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace").strip()


def _connect(settings: Settings) -> imaplib.IMAP4_SSL:
    if not settings.gmail_imap_user or not settings.gmail_imap_password:
        raise RuntimeError("GMAIL_IMAP_USER and GMAIL_IMAP_PASSWORD must be set in .env")
    client = imaplib.IMAP4_SSL(settings.gmail_imap_host, settings.gmail_imap_port)
    client.login(settings.gmail_imap_user, settings.gmail_imap_password)
    return client


def _find_drafts_mailbox(client: imaplib.IMAP4_SSL) -> str:
    status, boxes = client.list()
    if status != "OK" or not boxes:
        return "Drafts"
    names = []
    for raw in boxes:
        if not raw:
            continue
        match = re.search(r'"([^"]+)"\s*$', raw.decode(errors="replace"))
        if match:
            names.append(match.group(1))
    for candidate in ("[Gmail]/Drafts", "Drafts", "[Google Mail]/Drafts"):
        if candidate in names:
            return candidate
    for name in names:
        if name.lower().endswith("drafts"):
            return name
    return "Drafts"


def imap_status(settings: Settings) -> dict[str, object]:
    status: dict[str, object] = {
        "imap_host": settings.gmail_imap_host,
        "imap_user": settings.gmail_imap_user or None,
        "configured": bool(settings.gmail_imap_user and settings.gmail_imap_password),
    }
    if not status["configured"]:
        status["ok"] = False
        status["error"] = "missing GMAIL_IMAP_USER or GMAIL_IMAP_PASSWORD"
        return status
    try:
        client = _connect(settings)
        client.select("INBOX")
        _, counts = client.search(None, "UNSEEN")
        unseen = len(counts[0].split()) if counts and counts[0] else 0
        status["ok"] = True
        status["unread_inbox"] = unseen
        status["drafts_mailbox"] = _find_drafts_mailbox(client)
        client.logout()
    except imaplib.IMAP4.error as exc:
        status["ok"] = False
        status["error"] = str(exc)
    except Exception as exc:
        status["ok"] = False
        status["error"] = str(exc)
    return status


def _message_from_rfc822(
    raw: bytes,
    *,
    uid: str,
    settings: Settings,
) -> NormalizedMessage:
    msg = email.message_from_bytes(raw)
    sender = _decode_header_value(msg.get("From")) or "unknown@unknown"
    subject = _decode_header_value(msg.get("Subject")) or "(no subject)"
    body = _extract_body(msg)
    message_id = (msg.get("Message-ID") or uid).strip()
    thread_id = (msg.get("Thread-Index") or msg.get("In-Reply-To") or message_id).strip()
    return NormalizedMessage(
        sender=sender,
        subject=subject,
        text=body,
        conversation_id=thread_id,
        message_id=uid,
        received_at=datetime.now(timezone.utc),
    )


def fetch_gmail_imap_message(settings: Settings, uid: str) -> NormalizedMessage:
    client = _connect(settings)
    try:
        client.select(settings.gmail_imap_mailbox)
        status, data = client.uid("fetch", uid, "(RFC822)")
        if status != "OK" or not data or not data[0]:
            raise RuntimeError(f"IMAP fetch failed for uid {uid}")
        raw = data[0][1]
        if not isinstance(raw, bytes):
            raise RuntimeError(f"Unexpected fetch payload for uid {uid}")
        return _message_from_rfc822(raw, uid=uid, settings=settings)
    finally:
        client.logout()


def poll_gmail_imap(settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
    from contactus.intake import _load_seen, _save_seen

    client = _connect(settings)
    messages: list[NormalizedMessage] = []
    seen = _load_seen(settings)
    try:
        client.select(settings.gmail_imap_mailbox)
        status, data = client.uid("search", None, settings.gmail_imap_search)
        if status != "OK" or not data or not data[0]:
            return []
        uids = data[0].split()
        uids = uids[-limit:] if len(uids) > limit else uids
        for uid_b in reversed(uids):
            uid = uid_b.decode()
            if uid in seen:
                continue
            status, fetched = client.uid("fetch", uid, "(RFC822)")
            if status != "OK" or not fetched or not fetched[0]:
                continue
            raw = fetched[0][1]
            if not isinstance(raw, bytes):
                continue
            message = _message_from_rfc822(raw, uid=uid, settings=settings)
            messages.append(message)
            seen.add(uid)
        _save_seen(settings, seen)
        return messages
    finally:
        client.logout()


def create_gmail_imap_draft(
    settings: Settings,
    *,
    to: str,
    subject: str,
    body: str,
    reply_to_uid: str | None = None,
) -> str | None:
    if not settings.gmail_create_drafts:
        return None

    in_reply_to = ""
    references = ""
    if reply_to_uid:
        client = _connect(settings)
        try:
            client.select(settings.gmail_imap_mailbox)
            status, data = client.uid("fetch", reply_to_uid, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID REFERENCES)])")
            if status == "OK" and data and data[0] and isinstance(data[0][1], bytes):
                header = data[0][1].decode(errors="replace")
                mid = re.search(r"Message-ID:\s*(.+)", header, re.I)
                refs = re.search(r"References:\s*(.+)", header, re.I)
                if mid:
                    in_reply_to = mid.group(1).strip()
                    references = refs.group(1).strip() if refs else in_reply_to
        finally:
            client.logout()

    name, addr = parseaddr(to)
    mime = MIMEText(body, "plain", "utf-8")
    mime["To"] = formataddr((name, addr)) if name else addr
    mime["Subject"] = subject
    if in_reply_to:
        mime["In-Reply-To"] = in_reply_to
        mime["References"] = references or in_reply_to

    client = _connect(settings)
    try:
        drafts_box = _find_drafts_mailbox(client)
        status = client.append(
            drafts_box,
            "\\Draft",
            imaplib.Time2Internaldate(datetime.now(timezone.utc)),
            mime.as_bytes(),
        )
        if status[0] != "OK":
            raise RuntimeError(f"IMAP append to {drafts_box} failed: {status}")
        return f"imap-draft:{drafts_box}"
    finally:
        client.logout()
