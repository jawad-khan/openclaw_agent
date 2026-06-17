from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx

from contactus.config import Settings
from contactus.models import ExtractedEntities, NormalizedMessage


class InfoLayer:
    """Clean interface for lead/contact storage. v1: Airtable or local JSON fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.local_store = settings.data_dir / "leads.json"

    @property
    def airtable_ready(self) -> bool:
        return bool(self.settings.airtable_api_key and self.settings.airtable_base_id)

    def _load_local(self) -> list[dict]:
        if not self.local_store.exists():
            return []
        return json.loads(self.local_store.read_text(encoding="utf-8"))

    def _save_local(self, records: list[dict]) -> None:
        self.local_store.write_text(json.dumps(records, indent=2), encoding="utf-8")

    def find_or_create_contact(self, sender: str, entities: ExtractedEntities) -> str:
        records = self._load_local()
        for record in records:
            if record.get("email") == sender:
                record.update(
                    {
                        "name": entities.name or record.get("name"),
                        "company": entities.company or record.get("company"),
                        "country": entities.country or record.get("country"),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                self._save_local(records)
                return record["id"]
        contact_id = str(uuid4())
        records.append(
            {
                "id": contact_id,
                "email": sender,
                "name": entities.name,
                "company": entities.company,
                "country": entities.country,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        self._save_local(records)
        return contact_id

    def create_lead(
        self,
        message: NormalizedMessage,
        entities: ExtractedEntities,
    ) -> str:
        contact_id = self.find_or_create_contact(message.sender, entities)
        lead_id = str(uuid4())
        payload = {
            "id": lead_id,
            "contact_id": contact_id,
            "conversation_id": message.conversation_id,
            "email": message.sender,
            "company": entities.company,
            "country": entities.country,
            "domain_industry": entities.domain_industry,
            "project_summary": entities.ask_summary,
            "project_type": entities.project_type,
            "budget": entities.budget,
            "timeline": entities.timeline,
            "source": "contactus@",
            "status": "Extracted",
            "received_at": message.received_at.isoformat(),
        }
        if self.airtable_ready:
            self._airtable_create(self.settings.airtable_leads_table, payload)
        else:
            records = self._load_local()
            records.append(payload)
            self._save_local(records)
        return lead_id

    def log_interaction(self, message: NormalizedMessage, *, lead_id: str | None, summary: str) -> None:
        payload = {
            "conversation_id": message.conversation_id,
            "message_id": message.message_id,
            "lead_id": lead_id,
            "summary": summary,
            "received_at": message.received_at.isoformat(),
        }
        if self.airtable_ready:
            self._airtable_create(self.settings.airtable_interactions_table, payload)
        else:
            path = self.settings.data_dir / "interactions.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload) + "\n")

    def _airtable_create(self, table: str, fields: dict) -> None:
        url = f"https://api.airtable.com/v0/{self.settings.airtable_base_id}/{table}"
        headers = {
            "Authorization": f"Bearer {self.settings.airtable_api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=headers, json={"fields": fields})
            response.raise_for_status()

    def notify_sales(self, message: NormalizedMessage, entities: ExtractedEntities, lead_id: str) -> None:
        body = {
            "event": "new_lead",
            "lead_id": lead_id,
            "sender": message.sender,
            "subject": message.subject,
            "company": entities.company,
            "summary": entities.ask_summary,
        }
        if self.settings.notify_webhook_url:
            with httpx.Client(timeout=15.0) as client:
                client.post(self.settings.notify_webhook_url, json=body)
        else:
            path = self.settings.data_dir / "notifications.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(body) + "\n")
