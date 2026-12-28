"""Call status and <Connect> action callbacks."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import Services, services
from app.integrations.twilio.twiml import hangup_twiml
from app.observability.log import log_event

router = APIRouter()


@router.post("/twilio/voice/connect-action")
async def connect_action(request: Request, svc: Annotated[Services, Depends(services)]) -> Response:
    form = await svc.signature.check_webhook(request)
    # HandoffData carries only our {"reason": ...} JSON, but it is not logged in case that changes.
    log_event(
        "relay_ended",
        call_sid=form.get("CallSid", ""),
        reason=form.get("SessionStatus", ""),
        duration_ms=_seconds_to_ms(form.get("SessionDuration")),
    )
    return Response(content=hangup_twiml(), media_type="application/xml")


@router.post("/twilio/voice/status", status_code=204)
async def status(request: Request, svc: Annotated[Services, Depends(services)]) -> Response:
    form = await svc.signature.check_webhook(request)
    log_event("call_status", call_sid=form.get("CallSid", ""), state=form.get("CallStatus", ""))
    return Response(status_code=204)


def _seconds_to_ms(value: str | None) -> int | None:
    try:
        return int(float(value) * 1000) if value else None
    except ValueError:
        return None
