"""Inbound call webhook: answer with Conversation Relay. No LLM or Memory work here."""

from fastapi import APIRouter, Request, Response

from app.api.deps import ServicesDep
from app.api.responses import xml
from app.integrations.twilio.twiml import (
    hangup_twiml,
    merged_call_twiml,
    say_and_hangup_twiml,
    witness_stream_twiml,
)
from app.services.sessions import Accepted, Refused

router = APIRouter()


@router.post("/twilio/voice/inbound")
async def inbound(request: Request, svc: ServicesDep) -> Response:
    form = await svc.signature.check_webhook(request)
    plan = await svc.sessions.begin_inbound(
        call_sid=form.get("CallSid", ""), caller=form.get("From", "")
    )
    if isinstance(plan, Accepted):
        settings = svc.settings
        if settings.witness_on_gemini and svc.voices is not None:
            # The witness speaks through Gemini Live; the state machine still decides every word.
            return xml(
                witness_stream_twiml(
                    host=settings.public_host, session_id=plan.session_id, token=plan.token
                )
            )
        return xml(
            merged_call_twiml(
                host=settings.public_host,
                session_id=plan.session_id,
                token=plan.token,
                greeting=plan.greeting,
                hints=",".join(settings.wake_phrases),
                voice=settings.witness_voice,
                speech_setup=settings.speech_setup,
            )
        )
    if isinstance(plan, Refused) and plan.message:
        return xml(say_and_hangup_twiml(plan.message))
    return xml(hangup_twiml())
