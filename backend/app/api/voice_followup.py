"""Follow-up call TwiML, after answering-machine detection (AGENTS.md 7.5).

| AnsweredBy        | Response                                                   |
| human, unknown    | Conversation Relay with the follow-up flow                 |
| machine_*         | Short pause, the detail-free voicemail line, then hang up  |
| fax               | Hang up                                                    |
"""

from fastapi import APIRouter, Request, Response

from app.api.deps import ServicesDep
from app.api.responses import xml
from app.integrations.twilio.twiml import (
    followup_call_twiml,
    hangup_twiml,
    voicemail_twiml,
    witness_stream_twiml,
)
from app.services.sessions import Accepted, Voicemail

router = APIRouter()


@router.post("/twilio/voice/followup")
async def followup(request: Request, svc: ServicesDep, job: str = "") -> Response:
    form = await svc.signature.check_webhook(request)
    plan = await svc.sessions.begin_followup(
        job_id=job,
        call_sid=form.get("CallSid", ""),
        answered_by=form.get("AnsweredBy", "unknown") or "unknown",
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
            followup_call_twiml(
                host=settings.public_host,
                session_id=plan.session_id,
                token=plan.token,
                greeting=plan.greeting,
                hints=",".join(settings.wake_phrases),
                voice=settings.witness_voice,
                speech_setup=settings.speech_setup,
            )
        )
    if isinstance(plan, Voicemail):
        return xml(voicemail_twiml(plan.message))
    return xml(hangup_twiml())
