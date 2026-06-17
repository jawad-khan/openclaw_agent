from __future__ import annotations

import json
from pathlib import Path

from contactus.config import Settings
from contactus.models import AuditEntry


class AuditLog:
    def __init__(self, settings: Settings) -> None:
        self.log_dir = settings.data_dir / "audit"

    def append(self, entry: AuditEntry) -> AuditEntry:
        path = self.log_dir / f"{entry.timestamp.date().isoformat()}.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(entry.model_dump_json() + "\n")
        return entry

    def log_event(
        self,
        event: str,
        *,
        message_id: str | None = None,
        conversation_id: str | None = None,
        payload: dict | None = None,
    ) -> AuditEntry:
        return self.append(
            AuditEntry(
                event=event,
                message_id=message_id,
                conversation_id=conversation_id,
                payload=payload or {},
            )
        )

    def tail(self, limit: int = 20) -> list[AuditEntry]:
        files = sorted(self.log_dir.glob("*.jsonl"))
        entries: list[AuditEntry] = []
        for path in reversed(files):
            lines = path.read_text(encoding="utf-8").splitlines()
            for line in reversed(lines):
                if not line.strip():
                    continue
                entries.append(AuditEntry.model_validate_json(line))
                if len(entries) >= limit:
                    return list(reversed(entries))
        return list(reversed(entries))
