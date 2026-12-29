"""The browser as a phone: Twilio Voice SDK tokens, and the TwiML App webhook it calls through.

The browser can only join its own test call's conference: the number it reaches is fixed on the
server, never taken from the page, so the page cannot place calls on the account.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant

from app.api.deps import ServicesDep
from app.api.responses import xml
from app.api.web.common import AccountDep, fail, require_fetch
from app.domain.phones import client_identity
from app.domain.scheduling import zone_of
from app.integrations.twilio.twiml import conference_twiml, hangup_twiml
from app.observability.log import log_event

router = APIRouter()

TOKEN_SECONDS = 3600


class TokenRequest(BaseModel):
    time_zone: Annotated[str | None, Field(default=None, alias="timeZone", max_length=64)]


@router.post("/api/voice/token", dependencies=[Depends(require_fetch)])
async def voice_token(
    body: TokenRequest, account: AccountDep, svc: ServicesDep
) -> dict[str, object]:
    rest = svc.twilio_rest
    app_sid = svc.settings.twilio_twiml_app_sid
    if rest is None or not app_sid:
        fail(503, "not-configured")
    identity = client_identity(account.id)
    zone = body.time_zone if zone_of(body.time_zone) is not None else None
    async with svc.db.unit() as repo:  # the witness knows this browser as a caller
        user, _ = await repo.users.get_or_create(identity, timezone=zone)
        if zone and user.timezone != zone:
            await repo.users.set_timezone(user.id, zone)
    token = AccessToken(
        rest.account_sid,
        rest.api_key,
        rest.api_secret,
        identity=identity.removeprefix("client:"),
        ttl=TOKEN_SECONDS,
    )
    token.add_grant(VoiceGrant(outgoing_application_sid=app_sid, incoming_allow=True))
    return {"token": token.to_jwt(), "identity": identity, "expiresIn": TOKEN_SECONDS}


@router.post("/twilio/voice/browser")
async def browser_call(request: Request, svc: ServicesDep) -> Response:
    """The TwiML App's voice URL: the browser joins its own test call, and nothing else."""
    form = await svc.signature.check_webhook(request)
    caller = form.get("From", "")
    test_call_id = form.get("callId", "")
    if svc.simulation is None or not caller.startswith("client:") or not test_call_id:
        return xml(hangup_twiml())
    if form.get("listen") == "1":
        room = svc.simulation.listener_conference(test_call_id, caller)
        if room is None:
            return xml(hangup_twiml())
        return xml(conference_twiml(room, label="listener", listen_only=True))
    conference = await svc.simulation.browser_joined(test_call_id, caller)
    if conference is None:
        log_event("browser_call_refused", call_sid=form.get("CallSid", ""))
        return xml(hangup_twiml())
    return xml(conference_twiml(conference, label="you"))
