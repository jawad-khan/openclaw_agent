from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import httpx

from contactus.channels.base import BaseChannel, ChannelNotSupported
from contactus.config import Settings
from contactus.models import NormalizedMessage


class WhatsAppChannel(BaseChannel):
    """WhatsApp Cloud API channel. Inbound is webhook-only; outbound via Graph API."""

    name = "whatsapp"

    def is_active(self, settings: Settings) -> bool:
        return settings.whatsapp_configured()

    def supports_polling(self) -> bool:
        return False

    def status(self, settings: Settings) -> dict[str, object]:
        return {
            "channel": self.name,
            "configured": settings.whatsapp_configured(),
            "phone_number_id": settings.whatsapp_phone_number_id or None,
            "ingestion": "webhook (contactus serve)",
        }

    def poll(self, settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
        raise ChannelNotSupported(
            "WhatsApp is webhook-only; run `contactus serve` and configure the Cloud API webhook"
        )

    def parse_webhook(self, payload: dict) -> list[NormalizedMessage]:
        messages: list[NormalizedMessage] = []
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                contacts = {
                    c.get("wa_id"): c.get("profile", {}).get("name")
                    for c in value.get("contacts", [])
                }
                for msg in value.get("messages", []):
                    if msg.get("type") != "text":
                        continue
                    wa_id = msg.get("from", "")
                    body = (msg.get("text", {}) or {}).get("body", "").strip()
                    if not body:
                        continue
                    name = contacts.get(wa_id) or wa_id
                    messages.append(
                        NormalizedMessage(
                            channel=self.name,
                            sender=f"{name} <{wa_id}>" if name != wa_id else wa_id,
                            subject="WhatsApp message",
                            text=body,
                            conversation_id=wa_id,
                            message_id=msg.get("id") or wa_id,
                            received_at=datetime.now(timezone.utc),
                        )
                    )
        return messages

    # ---- delivery --------------------------------------------------------------

    def _send_text(self, settings: Settings, to: str, text: str) -> str:
        url = (
            f"https://graph.facebook.com/{settings.whatsapp_graph_version}"
            f"/{settings.whatsapp_phone_number_id}/messages"
        )
        headers = {"Authorization": f"Bearer {settings.whatsapp_token}"}
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text},
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        sent = data.get("messages", [{}])
        return sent[0].get("id", "") if sent else ""

    def notify_review(
        self,
        settings: Settings,
        message: NormalizedMessage,
        text: str,
        draft_location: str,
    ) -> None:
        if not settings.whatsapp_review_recipient:
            return
        note = (
            f"Draft reply ready (WhatsApp from {message.sender}):\n\n"
            f"{text}\n\n"
            f"Approve with: contactus drafts send {Path(draft_location).stem}"
        )
        self._send_text(settings, settings.whatsapp_review_recipient, note)

    def send(self, settings: Settings, message: NormalizedMessage, text: str) -> str:
        to = message.conversation_id or message.sender
        if not to:
            raise ChannelNotSupported("WhatsApp send requires a recipient wa_id")
        return self._send_text(settings, to, text)
