ESCALATION_DRAFT = (
    "Thank you for your message about \"{subject}\". "
    "I am reviewing this with our team and will follow back with a detailed response shortly."
)


def _subject_for_reply(subject: str) -> str:
    if subject.lower().startswith("re:"):
        return subject
    return f"Re: {subject}"


def _ensure_draft(result, message, settings) -> None:
    if result.draft or result.route.value == "drop":
        return
    if result.escalated and settings.gmail_draft_escalations:
        result.draft = ESCALATION_DRAFT.format(subject=message.subject)


def _push_gmail_draft(result, message, settings, audit) -> None:
    from contactus.models import RouteAction

    if not result.draft or result.route == RouteAction.DROP:
        return
    provider = settings.email_provider.lower()
    if provider not in {"gmail", "gmail_imap"}:
        return
    try:
        subject = _subject_for_reply(message.subject)
        if provider == "gmail_imap":
            from contactus.gmail_imap import create_gmail_imap_draft

            draft_id = create_gmail_imap_draft(
                settings,
                to=message.sender,
                subject=subject,
                body=result.draft,
                reply_to_uid=message.message_id,
            )
        else:
            from contactus.gmail import create_gmail_draft

            draft_id = create_gmail_draft(
                settings,
                to=message.sender,
                subject=subject,
                body=result.draft,
                reply_to_message_id=message.message_id,
            )
        result.gmail_draft_id = draft_id
        audit.log_event(
            "gmail.draft_created",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"gmail_draft_id": draft_id},
        )
    except Exception as exc:
        audit.log_event(
            "gmail.draft_failed",
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            payload={"error": str(exc)},
        )
