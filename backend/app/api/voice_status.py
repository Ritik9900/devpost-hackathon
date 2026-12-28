"""Call status and <Connect> action callbacks (AGENTS.md 7.1).

Status callbacks may arrive twice or out of order; the services ignore anything that does not move a
job forward.
"""

from fastapi import APIRouter, Request, Response

from app.api.deps import ServicesDep
from app.api.responses import xml
from app.integrations.twilio.twiml import hangup_twiml
from app.observability.log import log_event

router = APIRouter()

_FINAL_CALL_STATUSES = frozenset({"completed", "busy", "no-answer", "failed", "canceled"})


@router.post("/twilio/voice/connect-action")
async def connect_action(request: Request, svc: ServicesDep) -> Response:
    form = await svc.signature.check_webhook(request)
    call_sid = form.get("CallSid", "")
    # HandoffData carries only our {"reason": ...} JSON, but it is not logged in case that changes.
    log_event(
        "relay_ended",
        call_sid=call_sid,
        reason=form.get("SessionStatus", ""),
        duration_ms=_seconds_to_ms(form.get("SessionDuration")),
    )
    await svc.sessions.call_ended(call_sid, "relay_ended")
    return xml(hangup_twiml())


@router.post("/twilio/voice/status", status_code=204)
async def status(request: Request, svc: ServicesDep, job: str = "") -> Response:
    form = await svc.signature.check_webhook(request)
    call_sid = form.get("CallSid", "")
    call_status = form.get("CallStatus", "")
    log_event("call_status", call_sid=call_sid, status=call_status, job_id=job or None)
    if job:
        await svc.followups.on_call_status(
            job_id=job, call_status=call_status, answered_by=form.get("AnsweredBy", "")
        )
    if call_status in _FINAL_CALL_STATUSES:
        await svc.sessions.call_ended(call_sid, "hangup")
    return Response(status_code=204)


def _seconds_to_ms(value: str | None) -> int | None:
    try:
        return int(float(value) * 1000) if value else None
    except ValueError:
        return None
