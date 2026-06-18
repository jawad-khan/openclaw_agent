from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    project_root: Path = Field(default_factory=lambda: Path.cwd())
    data_dir: Path = Field(default_factory=lambda: Path.cwd() / "data")

    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    ollama_embed_model: str = "nomic-embed-text"

    kb_similarity_floor: float = 0.55
    kb_top_k: int = 4

    airtable_api_key: str = ""
    airtable_base_id: str = ""
    airtable_leads_table: str = "Leads"
    airtable_interactions_table: str = "Interactions"

    notify_webhook_url: str = ""
    contactus_email_account: str = "contactus"

    email_provider: str = "demo"  # demo | gmail | gmail_imap | himalaya
    gog_account: str = ""
    gmail_inbox_query: str = "in:inbox is:unread"
    gmail_create_drafts: bool = True
    gmail_draft_escalations: bool = True

    gmail_imap_host: str = "imap.gmail.com"
    gmail_imap_port: int = 993
    gmail_imap_user: str = ""
    gmail_imap_password: str = ""
    gmail_imap_mailbox: str = "INBOX"
    gmail_imap_search: str = "UNSEEN"

    # Slack (polled via conversations.history)
    slack_enabled: bool = False
    slack_bot_token: str = ""
    slack_channels: str = ""  # comma-separated channel IDs; empty = watch the bot's DMs
    slack_review_channel: str = ""  # channel/DM ID to post draft notifications to

    # WhatsApp Cloud API (inbound via webhook, outbound via Graph API)
    whatsapp_enabled: bool = False
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""  # optional, enables X-Hub-Signature-256 verification
    whatsapp_review_recipient: str = ""  # phone number (wa_id) to send draft notifications to
    whatsapp_graph_version: str = "v21.0"

    demo_mode: bool = False

    def gmail_configured(self) -> bool:
        provider = self.email_provider.lower()
        if provider == "gmail_imap":
            return bool(self.gmail_imap_user and self.gmail_imap_password)
        if provider == "gmail":
            return bool(self.gog_account)
        return False

    def slack_configured(self) -> bool:
        return self.slack_enabled and bool(self.slack_bot_token)

    def whatsapp_configured(self) -> bool:
        return self.whatsapp_enabled and bool(
            self.whatsapp_token and self.whatsapp_phone_number_id
        )

    def slack_channel_ids(self) -> list[str]:
        return [c.strip() for c in self.slack_channels.split(",") if c.strip()]


def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "audit").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "kb").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "inbox").mkdir(parents=True, exist_ok=True)
    return settings
