from __future__ import annotations

from contactus.audit import AuditLog
from contactus.classify import classify_message, extract_entities
from contactus.config import Settings, get_settings
from contactus.draft import draft_reply
from contactus.gmail_draft import _ensure_draft
from contactus.info_layer import InfoLayer
from contactus.review import deliver_draft
from contactus.kb.retrieve import search_kb
from contactus.models import Intent, NormalizedMessage, RouteAction, TriageResult
from contactus.ollama_client import OllamaClient
from contactus.router import build_triage_result


def triage_message(message: NormalizedMessage, settings: Settings | None = None) -> TriageResult:
    settings = settings or get_settings()
    audit = AuditLog(settings)
    client = OllamaClient(settings)
    info = InfoLayer(settings)

    audit.log_event(
        "email.received",
        message_id=message.message_id,
        conversation_id=message.conversation_id,
        payload={"sender": message.sender, "subject": message.subject},
    )

    classification = classify_message(client, message)
    entities = extract_entities(client, message)

    audit.log_event(
        "classified",
        message_id=message.message_id,
        conversation_id=message.conversation_id,
        payload=classification.model_dump(),
    )

    kb_chunks: list = []
    retrieval_confidence = None
    if classification.intent in {Intent.EXPERTISE_QUERY, Intent.GENERAL_QUERY}:
        query = f"{message.subject}\n{message.text}"
        kb_chunks, retrieval_confidence = search_kb(query, settings)
        audit.log_event(
            "kb.retrieved",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={
                "retrieval_confidence": retrieval_confidence,
                "chunks": [c.model_dump() for c in kb_chunks],
            },
        )

    result = build_triage_result(
        message,
        classification,
        entities,
        kb_chunks=kb_chunks,
        retrieval_confidence=retrieval_confidence,
        draft=None,
        citations=[],
        lead_id=None,
        similarity_floor=settings.kb_similarity_floor,
    )

    if result.route == RouteAction.DRAFT_ACK and not result.escalated:
        lead_id = info.create_lead(message, entities)
        info.log_interaction(message, lead_id=lead_id, summary=entities.ask_summary or message.subject)
        info.notify_sales(message, entities, lead_id)
        audit.log_event(
            "lead.created",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"lead_id": lead_id},
        )
        result.lead_id = lead_id

    if result.route in {RouteAction.DRAFT_ANSWER, RouteAction.DRAFT_ACK} and not result.escalated:
        draft, citations = draft_reply(
            client,
            message,
            route=result.route,
            kb_chunks=kb_chunks,
            entities=entities,
        )
        result.draft = draft
        result.citations = citations
        audit.log_event(
            "draft.created",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"draft": draft, "citations": citations},
        )
    elif result.escalated:
        audit.log_event(
            "escalated",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"reason": result.escalation_reason},
        )
    elif result.route == RouteAction.DROP:
        audit.log_event(
            "spam.dropped",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
        )

    _ensure_draft(result, message, settings)
    deliver_draft(result, message, settings, audit)

    return result


def triage_gmail_id(gmail_id: str, settings: Settings | None = None) -> TriageResult:
    settings = settings or get_settings()
    if settings.email_provider.lower() == "gmail_imap":
        from contactus.gmail_imap import fetch_gmail_imap_message

        message = fetch_gmail_imap_message(settings, gmail_id)
    else:
        from contactus.gmail import fetch_gmail_message

        message = fetch_gmail_message(settings, gmail_id)
    return triage_message(message, settings)


def triage_batch(settings: Settings | None = None, *, limit: int = 20) -> list[TriageResult]:
    from contactus.intake import poll_all

    settings = settings or get_settings()
    messages = poll_all(settings, limit=limit)
    return [triage_message(message, settings) for message in messages]
