from __future__ import annotations

from contactus.channels.base import BaseChannel
from contactus.channels.gmail import GmailChannel
from contactus.channels.slack import SlackChannel
from contactus.channels.whatsapp import WhatsAppChannel
from contactus.config import Settings

_CHANNELS: list[BaseChannel] = [GmailChannel(), SlackChannel(), WhatsAppChannel()]


def all_channels() -> list[BaseChannel]:
    return list(_CHANNELS)


def active_channels(settings: Settings) -> list[BaseChannel]:
    return [c for c in _CHANNELS if c.is_active(settings)]


def pollable_channels(settings: Settings) -> list[BaseChannel]:
    return [c for c in active_channels(settings) if c.supports_polling()]


def get_channel(name: str) -> BaseChannel:
    for channel in _CHANNELS:
        if channel.name == name:
            return channel
    raise KeyError(name)
