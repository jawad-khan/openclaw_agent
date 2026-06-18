"""Minimal webhook server for WhatsApp Cloud API inbound messages.

WhatsApp cannot be polled, so inbound messages arrive here. Gmail and Slack
stay on the poll path (`contactus watch`). FastAPI/uvicorn are optional deps:
install with `pip install -e ".[serve]"`.
"""

import hashlib
import hmac
import json

from contactus.channels.whatsapp import WhatsAppChannel
from contactus.config import get_settings
from contactus.triage import triage_message


def create_app():
    try:
        from fastapi import FastAPI, Request, Response
    except ModuleNotFoundError as exc:  # pragma: no cover
        raise SystemExit(
            "WhatsApp webhook needs the serve extra. Install with:\n"
            '  pip install -e ".[serve]"'
        ) from exc

    app = FastAPI(title="contactus webhook", version="0.1.0")
    whatsapp = WhatsAppChannel()

    @app.get("/health")
    async def health() -> dict:
        settings = get_settings()
        return {"ok": True, "whatsapp_configured": settings.whatsapp_configured()}

    @app.get("/webhook/whatsapp")
    async def verify(request: Request):
        settings = get_settings()
        params = request.query_params
        if (
            params.get("hub.mode") == "subscribe"
            and params.get("hub.verify_token") == settings.whatsapp_verify_token
            and settings.whatsapp_verify_token
        ):
            return Response(content=params.get("hub.challenge", ""), media_type="text/plain")
        return Response(status_code=403)

    @app.post("/webhook/whatsapp")
    async def receive(request: Request) -> dict:
        settings = get_settings()
        raw = await request.body()

        if settings.whatsapp_app_secret:
            signature = request.headers.get("X-Hub-Signature-256", "")
            expected = "sha256=" + hmac.new(
                settings.whatsapp_app_secret.encode(), raw, hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(signature, expected):
                from fastapi import HTTPException

                raise HTTPException(status_code=403, detail="invalid signature")

        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            payload = {}

        messages = whatsapp.parse_webhook(payload)
        for message in messages:
            triage_message(message, settings)
        return {"status": "ok", "processed": len(messages)}

    return app


def serve(host: str = "0.0.0.0", port: int = 8080) -> None:
    try:
        import uvicorn
    except ModuleNotFoundError as exc:  # pragma: no cover
        raise SystemExit(
            "WhatsApp webhook needs the serve extra. Install with:\n"
            '  pip install -e ".[serve]"'
        ) from exc

    uvicorn.run(create_app(), host=host, port=port)
