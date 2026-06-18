"""Cross-channel draft review queue.

Every prepared reply is written to ``data/drafts/<channel>/<id>.json`` as the
source of truth, regardless of channel. For email we also create a native Gmail
draft; for all channels we post a review notification when configured. Nothing
is ever sent automatically - replies leave only via ``contactus drafts send``.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from contactus.config import Settings
from contactus.models import NormalizedMessage, RouteAction, TriageResult


def _drafts_root(settings: Settings) -> Path:
    return settings.data_dir / "drafts"


def _channel_dir(settings: Settings, channel: str) -> Path:
    path = _drafts_root(settings) / channel
    path.mkdir(parents=True, exist_ok=True)
    return path


def _draft_path(settings: Settings, channel: str, draft_id: str) -> Path:
    return _channel_dir(settings, channel) / f"{draft_id}.json"


def _write(record: dict, path: Path) -> None:
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")


def deliver_draft(
    result: TriageResult,
    message: NormalizedMessage,
    settings: Settings,
    audit,
) -> None:
    """Queue the draft locally, create a native draft (email), and notify review."""
    if not result.draft or result.route == RouteAction.DROP:
        return

    channel_name = message.channel or "email"
    record = {
        "id": result.audit_id,
        "channel": channel_name,
        "status": "pending",
        "to": message.sender,
        "conversation_id": message.conversation_id,
        "message_id": message.message_id,
        "subject": message.subject,
        "original_text": message.text,
        "draft": result.draft,
        "route": result.route.value,
        "escalated": result.escalated,
        "citations": result.citations,
        "native_draft": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    path = _draft_path(settings, channel_name, result.audit_id)
    _write(record, path)
    result.draft_location = str(path)
    result.draft_status = "pending"
    audit.log_event(
        "draft.queued",
        message_id=message.message_id,
        conversation_id=message.conversation_id,
        payload={"draft_location": str(path), "channel": channel_name},
    )

    try:
        from contactus.channels.registry import get_channel

        channel = get_channel(channel_name)
    except KeyError:
        channel = None

    if channel is None:
        return

    # Native draft (Gmail Drafts for email; no-op for chat channels).
    try:
        native = channel.create_native_draft(settings, message, result.draft)
        if native:
            result.gmail_draft_id = native
            record["native_draft"] = native
            _write(record, path)
            audit.log_event(
                "draft.native_created",
                message_id=message.message_id,
                conversation_id=message.conversation_id,
                payload={"native_draft": native, "channel": channel_name},
            )
    except Exception as exc:
        audit.log_event(
            "draft.native_failed",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"error": str(exc), "channel": channel_name},
        )

    # Review notification (Slack review channel / WhatsApp review recipient).
    try:
        channel.notify_review(settings, message, result.draft, str(path))
    except Exception as exc:
        audit.log_event(
            "draft.notify_failed",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"error": str(exc), "channel": channel_name},
        )


def _iter_draft_files(settings: Settings):
    root = _drafts_root(settings)
    if not root.exists():
        return
    yield from sorted(root.glob("*/*.json"))


def list_drafts(settings: Settings, *, status: str | None = None) -> dict:
    items = []
    for file in _iter_draft_files(settings):
        try:
            record = json.loads(file.read_text(encoding="utf-8"))
        except Exception:
            continue
        if status and record.get("status") != status:
            continue
        items.append(
            {
                "id": record.get("id"),
                "channel": record.get("channel"),
                "status": record.get("status"),
                "to": record.get("to"),
                "subject": record.get("subject"),
                "created_at": record.get("created_at"),
            }
        )
    return {"drafts": items, "count": len(items)}


def _find_draft(settings: Settings, draft_id: str) -> Path | None:
    for file in _iter_draft_files(settings):
        if file.stem == draft_id:
            return file
    return None


def get_draft(settings: Settings, draft_id: str) -> dict | None:
    path = _find_draft(settings, draft_id)
    if path is None:
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def discard(settings: Settings, draft_id: str) -> dict:
    path = _find_draft(settings, draft_id)
    if path is None:
        return {"id": draft_id, "status": "not_found"}
    record = json.loads(path.read_text(encoding="utf-8"))
    record["status"] = "discarded"
    record["discarded_at"] = datetime.now(timezone.utc).isoformat()
    _write(record, path)
    return {"id": draft_id, "status": "discarded"}


def mark_sent(settings: Settings, draft_id: str, send_ref: str | None = None) -> None:
    path = _find_draft(settings, draft_id)
    if path is None:
        return
    record = json.loads(path.read_text(encoding="utf-8"))
    record["status"] = "sent"
    record["sent_ref"] = send_ref
    record["sent_at"] = datetime.now(timezone.utc).isoformat()
    _write(record, path)


def send_draft(settings: Settings, draft_id: str) -> dict:
    from contactus.channels.base import ChannelNotSupported
    from contactus.channels.registry import get_channel

    record = get_draft(settings, draft_id)
    if record is None:
        return {"id": draft_id, "status": "not_found"}
    if record.get("status") == "sent":
        return {"id": draft_id, "status": "already_sent"}

    channel_name = record.get("channel", "email")
    message = NormalizedMessage(
        channel=channel_name,
        sender=record.get("to", "unknown"),
        subject=record.get("subject", ""),
        text=record.get("original_text", ""),
        conversation_id=record.get("conversation_id", ""),
        message_id=record.get("message_id", ""),
    )
    try:
        channel = get_channel(channel_name)
        ref = channel.send(settings, message, record.get("draft", ""))
    except ChannelNotSupported as exc:
        return {"id": draft_id, "status": "manual", "detail": str(exc)}
    except Exception as exc:
        return {"id": draft_id, "status": "error", "detail": str(exc)}

    mark_sent(settings, draft_id, send_ref=ref)
    return {"id": draft_id, "status": "sent", "ref": ref}
