"""An account's promises from its test calls, and the follow-up call that rings its browser."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import Services, ServicesDep
from app.api.web.common import (
    AccountDep,
    event_stream,
    fail,
    follow_up_failed,
    require_fetch,
)
from app.domain.conversation import Heard
from app.domain.phones import client_identity
from app.services.accounts import AccountView
from app.services.consent import ConsentService
from app.services.events import followup_topic
from app.services.web_views import AccountPromises

router = APIRouter(prefix="/api", dependencies=[Depends(require_fetch)])


class Answer(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=300)]


def _views(svc: Services) -> AccountPromises:
    return AccountPromises(svc.db)


async def _witness_user(svc: Services, account: AccountView) -> str | None:
    async with svc.db.unit() as repo:
        user = await repo.users.find_by_phone(client_identity(account.id))
    return user.id if user else None


@router.get("/promises")
async def promises(account: AccountDep, svc: ServicesDep) -> dict[str, object]:
    return {"promises": await _views(svc).list(account.id)}


@router.delete("/promises/{test_call_id}", status_code=204)
async def remove(test_call_id: str, account: AccountDep, svc: ServicesDep) -> None:
    await _views(svc).delete(account.id, test_call_id)


@router.delete("/promises", status_code=204)
async def clear(account: AccountDep, svc: ServicesDep) -> None:
    await _views(svc).delete(account.id)


@router.post("/promises/{test_call_id}/cancel-followup", status_code=204)
async def cancel_followup(test_call_id: str, account: AccountDep, svc: ServicesDep) -> None:
    await _views(svc).cancel_followups(account.id, test_call_id)


@router.post("/promises/{test_call_id}/follow-up-now")
async def follow_up_now(
    test_call_id: str, account: AccountDep, svc: ServicesDep
) -> dict[str, object]:
    """ "Call me now": the witness checks this promise in the next few seconds."""
    if not svc.throttles.call_now.allow(account.id):
        fail(429, "too-many-attempts")
    promise_id = await _views(svc).main_promise(account.id, test_call_id)
    if promise_id is None:
        fail(404, "not_found")
    outcome = await svc.followups.follow_up_now(promise_id, asked_by_user=True)
    if outcome.refusal is not None:
        follow_up_failed(outcome.refusal)
    return {"jobId": outcome.job_id, "at": outcome.run_at.isoformat() if outcome.run_at else None}


@router.post("/followups/stop", status_code=204)
async def stop_followups(account: AccountDep, svc: ServicesDep) -> None:
    """Withdraw consent: no more follow-up calls to this browser."""
    user_id = await _witness_user(svc, account)
    if user_id is not None:
        await ConsentService(svc.db).withdraw(user_id=user_id, call_sid=None, reason="stop")


@router.get("/followups/active")
async def active_followup(account: AccountDep, svc: ServicesDep) -> dict[str, object]:
    """The follow-up call ringing this browser now, so the page can show what it is about."""
    user_id = await _witness_user(svc, account)
    session_id = svc.sessions.live_followup_for(user_id) if user_id else None
    if session_id is None:
        return {"followUp": None}
    promise_id = svc.sessions.promise_of(session_id)
    found = await _views(svc).test_call_of_promise(promise_id) if promise_id else None
    return {
        "followUp": {
            "sessionId": session_id,
            "promiseId": found[0] if found else None,
            "scenarioId": found[1] if found else None,
        }
    }


async def _owned_followup(session_id: str, account: AccountView, svc: Services) -> None:
    user_id = await _witness_user(svc, account)
    if user_id is None or svc.sessions.owner_of(session_id) != user_id:
        fail(404, "not_found")


@router.get("/followups/{session_id}/events")
async def followup_events(
    session_id: str, request: Request, account: AccountDep, svc: ServicesDep
) -> StreamingResponse:
    await _owned_followup(session_id, account, svc)
    return event_stream(request, svc.bus, followup_topic(session_id))


@router.post("/followups/{session_id}/say", status_code=204)
async def followup_say(
    session_id: str, body: Answer, account: AccountDep, svc: ServicesDep
) -> None:
    """A tapped answer, for people not using a microphone. It counts as what they said."""
    await _owned_followup(session_id, account, svc)
    session = svc.sessions.live(session_id)
    if session is None:
        fail(404, "not_found")
    svc.bus.publish(
        followup_topic(session_id), {"type": "caption", "who": "you", "text": body.text}
    )
    await session.dispatch(Heard(body.text, final=True, at=svc.sessions.now()))
