from __future__ import annotations

from contactus.channels.base import BaseChannel, ChannelNotSupported
from contactus.config import Settings
from contactus.models import NormalizedMessage


class GmailChannel(BaseChannel):
    """Email channel backed by the existing Gmail IMAP (or gog API) intake."""

    name = "email"

    def is_active(self, settings: Settings) -> bool:
        return settings.gmail_configured()

    def status(self, settings: Settings) -> dict[str, object]:
        base: dict[str, object] = {
            "channel": self.name,
            "configured": settings.gmail_configured(),
            "provider": settings.email_provider,
        }
        if settings.email_provider.lower() == "gmail_imap":
            from contactus.gmail_imap import imap_status

            base.update(imap_status(settings))
        elif settings.email_provider.lower() == "gmail":
            from contactus.gmail import gog_status

            base.update(gog_status(settings))
        return base

    def poll(self, settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
        provider = settings.email_provider.lower()
        if provider == "gmail_imap":
            from contactus.gmail_imap import poll_gmail_imap

            return poll_gmail_imap(settings, limit=limit)
        if provider == "gmail":
            from contactus.gmail import poll_gmail

            return poll_gmail(settings, limit=limit)
        return []

    def create_native_draft(
        self, settings: Settings, message: NormalizedMessage, text: str
    ) -> str | None:
        from contactus.gmail_draft import _subject_for_reply

        provider = settings.email_provider.lower()
        subject = _subject_for_reply(message.subject)
        if provider == "gmail_imap":
            from contactus.gmail_imap import create_gmail_imap_draft

            return create_gmail_imap_draft(
                settings,
                to=message.sender,
                subject=subject,
                body=text,
                reply_to_uid=message.message_id,
            )
        if provider == "gmail":
            from contactus.gmail import create_gmail_draft

            return create_gmail_draft(
                settings,
                to=message.sender,
                subject=subject,
                body=text,
                reply_to_message_id=message.message_id,
            )
        return None

    def send(self, settings: Settings, message: NormalizedMessage, text: str) -> str:
        raise ChannelNotSupported(
            "Email replies are reviewed and sent from Gmail Drafts in the Gmail UI"
        )
