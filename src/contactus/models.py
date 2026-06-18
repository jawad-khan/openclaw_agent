from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class Intent(str, Enum):
    LEAD = "lead"
    EXPERTISE_QUERY = "expertise_query"
    GENERAL_QUERY = "general_query"
    SPAM = "spam"
    UNCERTAIN = "uncertain"


class RouteAction(str, Enum):
    DRAFT_ANSWER = "draft_answer"
    DRAFT_ACK = "draft_ack"
    ESCALATE = "escalate"
    DROP = "drop"


class NormalizedMessage(BaseModel):
    channel: str = "email"
    sender: str
    subject: str
    text: str
    conversation_id: str
    message_id: str = Field(default_factory=lambda: str(uuid4()))
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExtractedEntities(BaseModel):
    name: str | None = None
    company: str | None = None
    country: str | None = None
    domain_industry: str | None = None
    ask_summary: str | None = None
    project_type: str | None = None
    budget: str | None = None
    timeline: str | None = None


class KBChunk(BaseModel):
    text: str
    source: str
    section: str | None = None
    score: float


class ClassificationResult(BaseModel):
    intent: Intent
    classification_confidence: float
    sensitive: bool = False
    rationale: str = ""


class TriageResult(BaseModel):
    message: NormalizedMessage
    classification: ClassificationResult
    entities: ExtractedEntities
    route: RouteAction
    kb_chunks: list[KBChunk] = Field(default_factory=list)
    retrieval_confidence: float | None = None
    draft: str | None = None
    citations: list[str] = Field(default_factory=list)
    lead_id: str | None = None
    escalated: bool = False
    escalation_reason: str | None = None
    gmail_draft_id: str | None = None
    draft_location: str | None = None
    draft_status: str | None = None
    audit_id: str = Field(default_factory=lambda: str(uuid4()))


class AuditEntry(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    event: str
    message_id: str | None = None
    conversation_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
