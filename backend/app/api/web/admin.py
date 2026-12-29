"""The admin dashboard: calls, follow-ups per person, jobs and test calls.

Calls, jobs and live events are metadata only. The follow-ups view shows what was promised and when
it will be checked, with phone numbers masked and real callers' references shortened, and every view
is recorded in the logs.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import ServicesDep
from app.api.web.common import AdminDep, event_stream, fail, follow_up_failed, require_fetch
from app.services.events import ADMIN_TOPIC
from app.services.simulation import TestCallError
from app.services.web_views import AdminViews

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_fetch)])

Limit = Annotated[int, Query(ge=1, le=200)]


@router.get("/overview")
async def overview(_: AdminDep, svc: ServicesDep) -> dict[str, object]:
    simulation = svc.simulation
    return {
        "overview": await AdminViews(svc.db).overview(
            live_sessions=svc.sessions.live_count,
            active_test_call=simulation is not None and simulation.has_active,
        ),
        "simulationReady": simulation is not None,
    }


@router.get("/calls")
async def calls(_: AdminDep, svc: ServicesDep, limit: Limit = 50) -> dict[str, object]:
    return {"calls": await AdminViews(svc.db).calls(limit)}


@router.get("/jobs")
async def jobs(_: AdminDep, svc: ServicesDep, limit: Limit = 50) -> dict[str, object]:
    return {"jobs": await AdminViews(svc.db).jobs(limit)}


@router.get("/followups")
async def followups(_: AdminDep, svc: ServicesDep) -> dict[str, object]:
    """Per person: what to follow up and when (masked phone numbers and references)."""
    views = AdminViews(svc.db, simulated_number=svc.settings.sim_customer_number)
    return {"people": await views.followups()}


@router.post("/promises/{promise_id}/follow-up-now")
async def follow_up_now(promise_id: str, _: AdminDep, svc: ServicesDep) -> dict[str, object]:
    """Check this promise now. Consent, calling hours and caps still apply."""
    outcome = await svc.followups.follow_up_now(promise_id, asked_by_user=False)
    if outcome.refusal is not None:
        follow_up_failed(outcome.refusal)
    return {"jobId": outcome.job_id, "at": outcome.run_at.isoformat() if outcome.run_at else None}


@router.post("/promises/{promise_id}/cancel-followup", status_code=204)
async def cancel_followup(promise_id: str, _: AdminDep, svc: ServicesDep) -> None:
    await svc.followups.cancel(promise_id)


@router.get("/test-calls")
async def test_calls(_: AdminDep, svc: ServicesDep, limit: Limit = 20) -> dict[str, object]:
    return {"testCalls": await AdminViews(svc.db).test_calls(limit)}


@router.post("/test-calls/{test_call_id}/end", status_code=204)
async def end_test_call(test_call_id: str, _: AdminDep, svc: ServicesDep) -> None:
    if svc.simulation is None:
        fail(503, "not_configured")
    try:
        await svc.simulation.end(test_call_id, "ended_by_admin")
    except TestCallError as error:
        fail(404, error.code)


@router.get("/events")
async def events(request: Request, _: AdminDep, svc: ServicesDep) -> StreamingResponse:
    return event_stream(request, svc.bus, ADMIN_TOPIC)
