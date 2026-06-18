from __future__ import annotations

from contactus.config import Settings
from contactus.models import NormalizedMessage


class ChannelNotSupported(RuntimeError):
    """Raised when a channel does not support a requested operation (e.g. poll)."""


class BaseChannel:
    """Base class for channel adapters.

    Subclasses override only what they support. Defaults are safe no-ops or
    raise ``ChannelNotSupported`` so callers can probe capabilities.
    """

    name: str = "base"

    def is_active(self, settings: Settings) -> bool:
        return False

    def supports_polling(self) -> bool:
        return True

    def status(self, settings: Settings) -> dict[str, object]:
        return {"channel": self.name, "configured": self.is_active(settings)}

    def poll(self, settings: Settings, *, limit: int = 20) -> list[NormalizedMessage]:
        raise ChannelNotSupported(f"{self.name} does not support polling")

    def create_native_draft(
        self, settings: Settings, message: NormalizedMessage, text: str
    ) -> str | None:
        """Create a channel-native draft (e.g. Gmail Drafts). Returns a ref or None."""
        return None

    def notify_review(
        self,
        settings: Settings,
        message: NormalizedMessage,
        text: str,
        draft_location: str,
    ) -> None:
        """Post a notification about a queued draft to a review destination."""
        return None

    def send(self, settings: Settings, message: NormalizedMessage, text: str) -> str:
        """Send the approved reply on this channel. Returns a delivery ref."""
        raise ChannelNotSupported(f"{self.name} does not support programmatic send")
