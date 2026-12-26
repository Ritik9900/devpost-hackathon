"""Inbound call webhook: answer with Conversation Relay. No LLM or Memory work here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import Services, services
from app.domain import scripts
from app.integrations.twilio.twiml import merged_call_twiml
from app.observability.log import log_event

router = APIRouter()


@router.post("/twilio/voice/inbound")
async def inbound(request: Request, svc: Annotated[Services, Depends(services)]) -> Response:
    form = await svc.signature.check_webhook(request)
    call_sid = form.get("CallSid", "")
    session_id, token = svc.sessions.issue(call_sid)
    settings = svc.settings
    log_event(
        "inbound_call",
        session_id=session_id,
        call_sid=call_sid,
        speech_setup=settings.speech_setup,
    )
    twiml = merged_call_twiml(
        host=settings.public_host,
        session_id=session_id,
        token=token,
        greeting=scripts.spike_greeting(settings.wake_phrase),
        hints=",".join(settings.wake_phrases),
        voice=settings.witness_voice,
        speech_setup=settings.speech_setup,
    )
    return Response(content=twiml, media_type="application/xml")
