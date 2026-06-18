from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx

from contactus.channels.base import BaseChannel, ChannelNotSupported
from contactus.config import Settings
from contactus.models import NormalizedMessage

_API = "https://slack.com/api"


class SlackChannel(BaseChannel):
    """Slack channel: polls conversations.history, replies via chat.postMessage."""

    name = "slack"

    def is_active(self, settings: Settings) -> bool:
        return settings.slack_configured()

    # ---- low-level API helpers -------------------------------------------------

    def _call(
        self,
        settings: Settings,
        method: str,
        params: dict | None = None,
        *,
        post: bool = False,
    ) -> dict:
        headers = {"Authorization": f"Bearer {settings.slack_bot_token}"}
        with httpx.Client(timeout=30.0) as client:
            if post:
                resp = client.post(
                    f"{_API}/{method}", headers=headers, json=params or {}
                )
            else:
                resp = client.get(f"{_API}/{method}", headers=headers, params=params or {})
            resp.raise_for_status()
            data = resp.json()
        if not data.get("ok"):
            raise RuntimeError(f"slack {method} failed: {data.get('error', 'unknown')}")
        return data

    def _bot_user_id(self, settings: Settings) -> str | None:
        try:
            return self._call(settings, "auth.test").get("user_id")
        except Exception:
            return None

    def _watched_channels(self, settings: Settings) -> list[str]:
        ids = settings.slack_channel_ids()
        if ids:
            return ids
        # Default: the bot's open DMs.
        try:
            data = self._call(
                settings, "conversations.list", {"types": "im", "limit": 200}
            )
            return [c["id"] for c in data.get("channels", [])]
        except Exception:
            return []

    def _resolve_user(self, settings: Settings, user_id: str) -> str:
        if not user_id:
            return "unknown"
        try:
            data = self._call(settings, "users.info", {"user": user_id})
            profile = data.get("user", {}).get("profile", {})
            name = profile.get("real_name") or profile.get("display_name")
            return f"{name} <{user_id}>" if name else user_id
        except Exception:
            return user_id

    # ---- seen-state (last ts per channel) -------------------------------------

    def _seen_path(self, settings: Settings) -> Path:
        return settings.data_dir / "inbox" / "slack_seen.json"

    def _load_seen(self, settings: Settings) -> dict[str, str]:
        path = self._seen_path(settings)
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_seen(self, settings: Settings, seen: dict[str, str]) -> None:
        path = self._seen_path(settings)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(seen, indent=2), encoding="utf-8")

    # ---- intake ----------------------------------------------------------------

    def status(self, settings: Settings) -> dict[str, object]:
        base: dict[str, object] = {
            "channel": self.name,
            "configured": settings.slack_configured(),
        }
        if not settings.slack_configured():
            base["ok"] = False
            return base
        try:
            auth = self._call(settings, "auth.test")
            base["ok"] = True
            base["bot_user"] = auth.get("user")
            base["team"] = auth.get("team")
            base["watched_channels"] = len(self._watched_channels(settings))
        except Exception as exc:
            base["ok"] = False
            base["error"] = str(exc)
        return base

    def poll(self, settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
        bot_id = self._bot_user_id(settings)
        seen = self._load_seen(settings)
        messages: list[NormalizedMessage] = []

        for channel_id in self._watched_channels(settings):
            last_ts = seen.get(channel_id, "0")
            try:
                data = self._call(
                    settings,
                    "conversations.history",
                    {"channel": channel_id, "oldest": last_ts, "limit": limit},
                )
            except Exception:
                continue

            max_ts = last_ts
            # history returns newest-first; process oldest-first for stable ordering
            for msg in reversed(data.get("messages", [])):
                ts = msg.get("ts", "0")
                if ts <= last_ts:
                    continue
                if ts > max_ts:
                    max_ts = ts
                # skip bot's own messages, subtypes (joins/edits), and bot messages
                if msg.get("subtype") or msg.get("bot_id"):
                    continue
                user = msg.get("user", "")
                if bot_id and user == bot_id:
                    continue
                text = (msg.get("text") or "").strip()
                if not text:
                    continue
                sender = self._resolve_user(settings, user)
                messages.append(
                    NormalizedMessage(
                        channel=self.name,
                        sender=sender,
                        subject="Slack message",
                        text=text,
                        conversation_id=channel_id,
                        message_id=f"{channel_id}:{ts}",
                        received_at=datetime.now(timezone.utc),
                    )
                )
            seen[channel_id] = max_ts

        self._save_seen(settings, seen)
        return messages

    # ---- delivery --------------------------------------------------------------

    def _post(self, settings: Settings, channel: str, text: str, thread_ts: str | None) -> str:
        params: dict[str, object] = {"channel": channel, "text": text}
        if thread_ts:
            params["thread_ts"] = thread_ts
        data = self._call(settings, "chat.postMessage", params, post=True)
        return f"slack:{data.get('channel', channel)}:{data.get('ts', '')}"

    def _split_ref(self, message: NormalizedMessage) -> tuple[str, str | None]:
        channel = message.conversation_id
        thread_ts: str | None = None
        if message.message_id and ":" in message.message_id:
            channel, _, thread_ts = message.message_id.partition(":")
        return channel, thread_ts

    def notify_review(
        self,
        settings: Settings,
        message: NormalizedMessage,
        text: str,
        draft_location: str,
    ) -> None:
        if not settings.slack_review_channel:
            return
        note = (
            f"*Draft reply ready* (Slack from {message.sender})\n"
            f"> {message.text[:200]}\n\n"
            f"{text}\n\n"
            f"_Approve with_ `contactus drafts send {Path(draft_location).stem}`"
        )
        self._post(settings, settings.slack_review_channel, note, None)

    def send(self, settings: Settings, message: NormalizedMessage, text: str) -> str:
        channel, thread_ts = self._split_ref(message)
        if not channel:
            raise ChannelNotSupported("Slack send requires a channel id")
        return self._post(settings, channel, text, thread_ts)
