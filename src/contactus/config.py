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

    demo_mode: bool = False


def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "audit").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "kb").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "inbox").mkdir(parents=True, exist_ok=True)
    return settings
