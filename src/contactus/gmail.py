from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from contactus.config import Settings
from contactus.models import NormalizedMessage


def _run_gog(args: list[str], settings: Settings, *, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    cmd = ["gog", *args]
    if settings.gog_account:
        cmd.extend(["--account", settings.gog_account])
    cmd.extend(["--json", "--no-input"])
    env = None
    if settings.gog_account:
        import os

        env = os.environ.copy()
        env["GOG_ACCOUNT"] = settings.gog_account
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        input=stdin,
        check=False,
        env=env,
    )


def _parse_json(stdout: str) -> object:
    text = stdout.strip()
    if not text:
        return []
    return json.loads(text)


def _extract_email(value: object) -> str:
    if isinstance(value, str):
        match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", value)
        return match.group(0) if match else value
    if isinstance(value, dict):
        for key in ("email", "address", "addr", "value"):
            if value.get(key):
                return _extract_email(str(value[key]))
    return "unknown@unknown"


def _message_from_gog_detail(detail: dict, message_id: str) -> NormalizedMessage:
    sender = _extract_email(
        detail.get("from")
        or detail.get("sender")
        or detail.get("headers", {}).get("from")
        or detail.get("payload", {}).get("headers", {}).get("from")
    )
    subject = str(
        detail.get("subject")
        or detail.get("headers", {}).get("subject")
        or "(no subject)"
    )
    body = (
        detail.get("body")
        or detail.get("text")
        or detail.get("snippet")
        or detail.get("sanitizedContent")
        or detail.get("content")
        or ""
    )
    if isinstance(body, dict):
        body = body.get("text") or body.get("plain") or body.get("content") or ""
    thread_id = str(detail.get("threadId") or detail.get("thread_id") or message_id)
    return NormalizedMessage(
        sender=sender,
        subject=subject,
        text=str(body).strip(),
        conversation_id=thread_id,
        message_id=message_id,
    )


def fetch_gmail_message(settings: Settings, message_id: str) -> NormalizedMessage:
    result = _run_gog(
        ["gmail", "get", message_id, "--sanitize-content"],
        settings,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"gog gmail get failed for {message_id}")
    detail = _parse_json(result.stdout)
    if not isinstance(detail, dict):
        raise RuntimeError(f"Unexpected gmail get payload for {message_id}")
    return _message_from_gog_detail(detail, message_id)


def _iter_search_rows(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("messages", "items", "results", "data"):
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
        if payload.get("id"):
            return [payload]
    return []


def poll_gmail(settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
    from contactus.intake import _load_seen, _save_seen

    result = _run_gog(
        [
            "gmail",
            "messages",
            "search",
            settings.gmail_inbox_query,
            "--max",
            str(limit),
        ],
        settings,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "gog gmail messages search failed")

    seen = _load_seen(settings)
    messages: list[NormalizedMessage] = []
    rows = _iter_search_rows(_parse_json(result.stdout))

    for row in rows:
        message_id = str(row.get("id") or row.get("messageId") or row.get("message_id") or "")
        if not message_id or message_id in seen:
            continue
        try:
            message = fetch_gmail_message(settings, message_id)
        except RuntimeError:
            sender = _extract_email(row.get("from") or row.get("sender"))
            subject = str(row.get("subject") or "(no subject)")
            snippet = str(row.get("snippet") or row.get("body") or "")
            message = NormalizedMessage(
                sender=sender,
                subject=subject,
                text=snippet,
                conversation_id=str(row.get("threadId") or row.get("thread_id") or message_id),
                message_id=message_id,
            )
        messages.append(message)
        seen.add(message_id)

    _save_seen(settings, seen)
    return messages


def create_gmail_draft(
    settings: Settings,
    *,
    to: str,
    subject: str,
    body: str,
    reply_to_message_id: str | None = None,
) -> str | None:
    if not settings.gmail_create_drafts:
        return None

    args = [
        "gmail",
        "drafts",
        "create",
        "--to",
        to,
        "--subject",
        subject,
        "--body-file",
        "-",
    ]
    if reply_to_message_id:
        args.extend(["--reply-to-message-id", reply_to_message_id])

    result = _run_gog(args, settings, stdin=body)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "gog gmail drafts create failed")

    payload = _parse_json(result.stdout)
    if isinstance(payload, dict):
        draft_id = payload.get("id") or payload.get("draftId") or payload.get("draft_id")
        if draft_id:
            return str(draft_id)
    return "created"


def gog_status(settings: Settings) -> dict[str, object]:
    which = subprocess.run(["which", "gog"], capture_output=True, text=True, check=False)
    installed = which.returncode == 0
    status: dict[str, object] = {
        "gog_installed": installed,
        "gog_account": settings.gog_account or None,
        "email_provider": settings.email_provider,
    }
    if not installed:
        return status
    auth = subprocess.run(["gog", "auth", "list"], capture_output=True, text=True, check=False)
    status["auth_list_ok"] = auth.returncode == 0
    status["auth_accounts"] = auth.stdout.strip() if auth.returncode == 0 else auth.stderr.strip()
    return status
