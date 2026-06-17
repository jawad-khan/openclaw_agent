from __future__ import annotations

from contactus.models import (
    ClassificationResult,
    ExtractedEntities,
    Intent,
    KBChunk,
    NormalizedMessage,
    RouteAction,
    TriageResult,
)


def choose_route(
    classification: ClassificationResult,
    *,
    retrieval_confidence: float | None,
    similarity_floor: float,
) -> tuple[RouteAction, bool, str | None]:
    if classification.sensitive:
        return RouteAction.ESCALATE, True, "Sensitive topic — human review required."

    if classification.intent == Intent.SPAM:
        return RouteAction.DROP, False, None

    if classification.intent == Intent.UNCERTAIN or classification.classification_confidence < 0.55:
        return RouteAction.ESCALATE, True, "Low classification confidence."

    if classification.intent == Intent.LEAD:
        return RouteAction.DRAFT_ACK, False, None

    if classification.intent == Intent.GENERAL_QUERY:
        return RouteAction.DRAFT_ANSWER, False, None

    if classification.intent == Intent.EXPERTISE_QUERY:
        if retrieval_confidence is None or retrieval_confidence < similarity_floor:
            return RouteAction.ESCALATE, True, "No KB match above similarity floor."
        return RouteAction.DRAFT_ANSWER, False, None

    return RouteAction.ESCALATE, True, "Unhandled intent."


def build_triage_result(
    message: NormalizedMessage,
    classification: ClassificationResult,
    entities: ExtractedEntities,
    *,
    kb_chunks: list[KBChunk],
    retrieval_confidence: float | None,
    draft: str | None,
    citations: list[str],
    lead_id: str | None,
    similarity_floor: float,
) -> TriageResult:
    route, escalated, reason = choose_route(
        classification,
        retrieval_confidence=retrieval_confidence,
        similarity_floor=similarity_floor,
    )
    return TriageResult(
        message=message,
        classification=classification,
        entities=entities,
        route=route,
        kb_chunks=kb_chunks,
        retrieval_confidence=retrieval_confidence,
        draft=draft,
        citations=citations,
        lead_id=lead_id,
        escalated=escalated,
        escalation_reason=reason,
    )
