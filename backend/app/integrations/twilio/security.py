"""Twilio signature checks for webhooks and the Conversation Relay WebSocket (AGENTS.md 7.2)."""

import logging

from fastapi import HTTPException, Request, WebSocket
from twilio.request_validator import RequestValidator

from app.observability.log import log_event


class TwilioSignature:
    def __init__(self, auth_token: str, public_host: str) -> None:
        self._validator = RequestValidator(auth_token)
        self._host = public_host

    async def check_webhook(self, request: Request) -> dict[str, str]:
        form = {k: str(v) for k, v in (await request.form()).items()}
        query = f"?{request.url.query}" if request.url.query else ""
        url = f"https://{self._host}{request.url.path}{query}"
        signature = request.headers.get("X-Twilio-Signature", "")
        valid = bool(self._validator.validate(url, form, signature))
        log_event(
            "signature_check",
            level=logging.INFO if valid else logging.WARNING,
            path=request.url.path,
            valid=valid,
        )
        if not valid:
            raise HTTPException(status_code=403)
        return form

    def websocket_is_valid(self, ws: WebSocket) -> bool:
        # [VERIFY] milestone 0: that Twilio signs the exact wss:// URL from the TwiML.
        url = f"wss://{self._host}{ws.url.path}"
        signature = ws.headers.get("X-Twilio-Signature", "")
        valid = bool(self._validator.validate(url, {}, signature))
        log_event(
            "signature_check",
            level=logging.INFO if valid else logging.WARNING,
            path=ws.url.path,
            valid=valid,
        )
        return valid
