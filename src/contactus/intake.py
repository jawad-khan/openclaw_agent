from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from contactus.config import Settings
from contactus.models import NormalizedMessage

DEMO_MESSAGES = [
    NormalizedMessage(
        sender="jane@acmecorp.com",
        subject="AI consulting for healthcare data platform",
        text=(
            "Hi, we're Acme Corp (US) building a healthcare analytics platform. "
            "We need help with ML pipeline design and HIPAA-aware architecture. "
            "Budget around $200k, timeline Q3. Can you share relevant experience?"
        ),
        conversation_id="demo-conv-1",
    ),
    NormalizedMessage(
        sender="info@cheap-seo.net",
        subject="BUY BACKLINKS NOW!!!",
        text="Guaranteed #1 Google ranking. Click here for miracle SEO.",
        conversation_id="demo-conv-2",
    ),
    NormalizedMessage(
        sender="alex@startup.io",
        subject="What engagement models do you offer?",
        text="We're exploring vendors for a 6-month product build. What does your typical engagement look like?",
        conversation_id="demo-conv-3",
    ),
]


def _conversation_id(sender: str, subject: str) -> str:
    return sha256(f"{sender}:{subject}".encode()).hexdigest()[:16]


def _seen_path(settings: Settings) -> Path:
    return settings.data_dir / "inbox" / "seen.json"


def _load_seen(settings: Settings) -> set[str]:
    path = _seen_path(settings)
    if not path.exists():
        return set()
    return set(json.loads(path.read_text(encoding="utf-8")))


def _save_seen(settings: Settings, seen: set[str]) -> None:
    _seen_path(settings).write_text(json.dumps(sorted(seen)), encoding="utf-8")


def poll_himalaya(settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
    cmd = [
        "himalaya",
        "envelope",
        "list",
        "--account",
        settings.contactus_email_account,
        "--page-size",
        str(limit),
        "--output",
        "json",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "himalaya poll failed")

    envelopes = json.loads(result.stdout or "[]")
    seen = _load_seen(settings)
    messages: list[NormalizedMessage] = []

    for envelope in envelopes:
        env_id = str(envelope.get("id") or envelope.get("envelope_id") or "")
        if not env_id or env_id in seen:
            continue
        read_cmd = [
            "himalaya",
            "message",
            "read",
            env_id,
            "--account",
            settings.contactus_email_account,
            "--output",
            "json",
        ]
        read_result = subprocess.run(read_cmd, capture_output=True, text=True, check=False)
        if read_result.returncode != 0:
            continue
        detail = json.loads(read_result.stdout or "{}")
        sender = (
            detail.get("from", {}).get("addr")
            or detail.get("from", {}).get("address")
            or envelope.get("from", "unknown@unknown")
        )
        subject = detail.get("subject") or envelope.get("subject") or "(no subject)"
        text = detail.get("body", {}).get("text") or detail.get("text") or ""
        message = NormalizedMessage(
            sender=str(sender),
            subject=str(subject),
            text=str(text),
            conversation_id=_conversation_id(str(sender), str(subject)),
            message_id=env_id,
            received_at=datetime.now(timezone.utc),
        )
        messages.append(message)
        seen.add(env_id)

    _save_seen(settings, seen)
    return messages


def _poll_demo(settings: Settings, *, limit: int) -> list[NormalizedMessage]:
    seen = _load_seen(settings)
    fresh = [m for m in DEMO_MESSAGES if m.message_id not in seen]
    for message in fresh:
        seen.add(message.message_id)
    _save_seen(settings, seen)
    return fresh[:limit]


def poll_inbox(settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
    provider = settings.email_provider.lower()
    if settings.demo_mode or provider == "demo":
        return _poll_demo(settings, limit=limit)
    if provider == "gmail":
        from contactus.gmail import poll_gmail

        return poll_gmail(settings, limit=limit)
    if provider == "gmail_imap":
        from contactus.gmail_imap import poll_gmail_imap

        return poll_gmail_imap(settings, limit=limit)
    return poll_himalaya(settings, limit=limit)


def poll_all(settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
    """Poll every active, pollable channel (Gmail IMAP, Slack). WhatsApp arrives via webhook."""
    if settings.demo_mode or settings.email_provider.lower() == "demo":
        return _poll_demo(settings, limit=limit)

    import sys

    from contactus.channels.base import ChannelNotSupported
    from contactus.channels.registry import pollable_channels

    messages: list[NormalizedMessage] = []
    for channel in pollable_channels(settings):
        try:
            messages.extend(channel.poll(settings, limit=limit))
        except ChannelNotSupported:
            continue
        except Exception as exc:  # one bad channel must not stop the others
            print(f"[poll_all] {channel.name} poll failed: {exc}", file=sys.stderr)
    return messages
