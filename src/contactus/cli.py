from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from contactus.audit import AuditLog
from contactus.config import get_settings
from contactus.kb.store import KBStore
from contactus.models import NormalizedMessage, TriageResult
from contactus.ollama_client import OllamaClient
from contactus.triage import triage_batch, triage_gmail_id, triage_message

app = typer.Typer(no_args_is_help=True, add_completion=False, name="contactus")
kb_app = typer.Typer(no_args_is_help=True, name="kb")
app.add_typer(kb_app, name="kb")
drafts_app = typer.Typer(no_args_is_help=True, name="drafts")
app.add_typer(drafts_app, name="drafts")

console = Console()


def _print_json(data: object) -> None:
    if isinstance(data, list):
        payload = [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item
            for item in data
        ]
    elif hasattr(data, "model_dump"):
        payload = data.model_dump(mode="json")
    else:
        payload = data
    typer.echo(json.dumps(payload, indent=2))


@app.command("health")
def health() -> None:
    """Check Ollama and each configured channel (Gmail, Slack, WhatsApp)."""
    from contactus.channels.registry import all_channels

    settings = get_settings()
    client = OllamaClient(settings)
    ok = client.health()

    channels: dict[str, object] = {}
    active_unhealthy = False
    for channel in all_channels():
        status = channel.status(settings)
        channels[channel.name] = status
        if channel.is_active(settings) and status.get("ok") is False:
            active_unhealthy = True

    _print_json(
        {
            "ollama": ok,
            "host": settings.ollama_host,
            "model": settings.ollama_model,
            "demo_mode": settings.demo_mode,
            "channels": channels,
        }
    )
    if not ok or active_unhealthy:
        raise typer.Exit(code=1)


@app.command("watch")
def watch(
    max_messages: Annotated[int, typer.Option("--max", help="Max unread messages per run")] = 3,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON")] = True,
) -> None:
    """Poll unread mail via IMAP/API, triage, and save Gmail drafts (never send)."""
    settings = get_settings()
    results = triage_batch(settings, limit=max_messages)
    drafted = [r for r in results if r.gmail_draft_id or r.draft]
    if json_output:
        _print_json(
            {
                "processed": len(results),
                "drafted": len(drafted),
                "results": [r.model_dump(mode="json") for r in results],
            }
        )
    else:
        if not results:
            console.print("HEARTBEAT_OK — no new unread mail.")
        for result in results:
            console.print(f"{result.message.subject} -> {result.route.value}")
            if result.gmail_draft_id:
                console.print(f"  draft: {result.gmail_draft_id}")


@app.command("poll")
def poll(
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON")] = True,
    limit: int = 20,
) -> None:
    """Fetch new contact-us messages (demo or Himalaya IMAP)."""
    from contactus.intake import poll_inbox

    settings = get_settings()
    messages = poll_inbox(settings, limit=limit)
    if json_output:
        _print_json(messages)
    else:
        table = Table(title="New messages")
        table.add_column("From")
        table.add_column("Subject")
        for message in messages:
            table.add_row(message.sender, message.subject)
        console.print(table)


@app.command("triage")
def triage(
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON")] = True,
    message_file: Annotated[
        Path | None,
        typer.Option("--message-file", help="Triage one normalized message JSON file"),
    ] = None,
    gmail_id: Annotated[
        str | None,
        typer.Option("--gmail-id", help="Triage one Gmail message by id"),
    ] = None,
) -> None:
    """Run full triage pipeline on polled or provided messages."""
    settings = get_settings()
    if gmail_id:
        results = [triage_gmail_id(gmail_id, settings)]
    elif message_file:
        message = NormalizedMessage.model_validate_json(message_file.read_text(encoding="utf-8"))
        results = [triage_message(message, settings)]
    else:
        results = triage_batch(settings)
    if json_output:
        _print_json(results)
    else:
        for result in results:
            console.print(f"[bold]{result.message.subject}[/bold] -> {result.route.value}")
            if result.draft:
                console.print(result.draft)


@app.command("approve-preview")
def approve_preview(
    triage_file: Annotated[
        Path | None,
        typer.Argument(help="JSON file from contactus triage, or '-' for stdin"),
    ] = None,
) -> None:
    """Format triage results for human approval (Lobster gate input)."""
    if triage_file is None or str(triage_file) == "-":
        raw = json.loads(sys.stdin.read())
    else:
        raw = json.loads(triage_file.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else [raw]
    previews = []
    for item in items:
        result = TriageResult.model_validate(item)
        if result.draft:
            previews.append(
                {
                    "draft_id": result.audit_id,
                    "channel": result.message.channel,
                    "message_id": result.message.message_id,
                    "to": result.message.sender,
                    "subject": f"Re: {result.message.subject}",
                    "draft": result.draft,
                    "route": result.route.value,
                    "citations": result.citations,
                    "gmail_draft_id": result.gmail_draft_id,
                    "draft_location": result.draft_location,
                }
            )
    _print_json({"pending_approvals": previews, "count": len(previews)})


@app.command("audit-tail")
def audit_tail(
    limit: Annotated[int, typer.Option("--limit", help="Number of entries")] = 20,
) -> None:
    """Show recent audit log entries."""
    settings = get_settings()
    entries = AuditLog(settings).tail(limit=limit)
    _print_json(entries)


@kb_app.command("ingest")
def kb_ingest(
    sources_file: Annotated[
        Path,
        typer.Option("--sources", help="JSON file with urls and pdfs arrays"),
    ] = Path("kb/sources.example.json"),
) -> None:
    """Ingest website URLs and PDFs into the local Chroma KB."""
    settings = get_settings()
    spec = json.loads(sources_file.read_text(encoding="utf-8"))
    urls = spec.get("urls", [])
    pdfs = [Path(p) for p in spec.get("pdfs", []) if Path(p).exists()]
    store = KBStore(settings)
    counts = store.ingest_sources(urls, pdfs)
    _print_json({"ingested": counts, "total_chunks": store.count()})


@kb_app.command("search")
def kb_search(
    query: str,
    top_k: int = 4,
) -> None:
    """Search the knowledge base."""
    from contactus.kb.retrieve import search_kb

    settings = get_settings()
    chunks, best = search_kb(query, settings, top_k=top_k)
    _print_json({"query": query, "best_score": best, "chunks": chunks})


@app.command("demo-reset")
def demo_reset() -> None:
    """Clear demo seen-state so sample emails can be reprocessed."""
    settings = get_settings()
    seen = settings.data_dir / "inbox" / "seen.json"
    if seen.exists():
        seen.unlink()
    console.print("Demo inbox reset.")


@drafts_app.command("list")
def drafts_list(
    status: Annotated[
        str | None,
        typer.Option("--status", help="Filter by status: pending | sent | discarded"),
    ] = None,
) -> None:
    """List queued draft replies across all channels."""
    from contactus.review import list_drafts

    _print_json(list_drafts(get_settings(), status=status))


@drafts_app.command("show")
def drafts_show(draft_id: str) -> None:
    """Show a single queued draft (original message + proposed reply)."""
    from contactus.review import get_draft

    record = get_draft(get_settings(), draft_id)
    if record is None:
        console.print(f"Draft {draft_id} not found.")
        raise typer.Exit(code=1)
    _print_json(record)


@drafts_app.command("send")
def drafts_send(draft_id: str) -> None:
    """Approve and send a queued draft on its channel (Slack/WhatsApp)."""
    from contactus.review import send_draft

    result = send_draft(get_settings(), draft_id)
    _print_json(result)
    if result.get("status") in {"not_found", "error"}:
        raise typer.Exit(code=1)


@drafts_app.command("discard")
def drafts_discard(draft_id: str) -> None:
    """Discard a queued draft so it is not sent."""
    from contactus.review import discard

    _print_json(discard(get_settings(), draft_id))


@app.command("serve")
def serve(
    host: Annotated[str, typer.Option("--host", help="Bind host")] = "0.0.0.0",
    port: Annotated[int, typer.Option("--port", help="Bind port")] = 8080,
) -> None:
    """Run the WhatsApp Cloud API webhook server (requires the [serve] extra)."""
    from contactus.server import serve as run_serve

    run_serve(host=host, port=port)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
