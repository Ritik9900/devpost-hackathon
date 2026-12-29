"""Test calls from the website: start one, watch it live, and control it."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import ServicesDep
from app.api.web.common import AccountDep, event_stream, fail, require_fetch
from app.db.models import TestCall
from app.domain.phones import client_identity
from app.services.events import test_call_topic
from app.services.simulation import Mode, SimulationService, TestCallError
from app.simulation.scenarios import Twist

router = APIRouter(prefix="/api/calls", dependencies=[Depends(require_fetch)])

_STATUS = {
    "busy": 409,
    "duplicate_id": 409,
    "daily_limit": 429,
    "account_limit": 429,
    "not_found": 404,
    "witness_absent": 409,
    "unknown_command": 422,
    "unknown_scenario": 422,
    "not_configured": 503,
}


class StartCall(BaseModel):
    # The page may choose the id, so it can show the call screen before the reply arrives.
    id: UUID | None = None
    scenario: Annotated[str, Field(max_length=16)]
    twist: Twist
    mode: Mode
    previous_reference: Annotated[
        str | None, Field(default=None, alias="previousReference", pattern=r"^[A-Za-z0-9]{1,12}$")
    ]


class Command(BaseModel):
    command: Literal["add", "introduce", "recap", "leave", "object"]


class Say(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=300)]
    to: Literal["company", "witness"]


def _simulation(svc: ServicesDep) -> SimulationService:
    if svc.simulation is None:
        fail(503, "not_configured")
    return svc.simulation


def _fail(error: TestCallError) -> None:
    fail(_STATUS.get(error.code, 400), error.code)


@router.get("/limits")
async def limits(account: AccountDep, svc: ServicesDep) -> dict[str, object]:
    simulation = svc.simulation
    if simulation is None:
        return {"ready": False, "callsLeft": 0}
    return {"ready": True, "callsLeft": await simulation.calls_left(account.id)}


@router.post("", status_code=201)
async def start(body: StartCall, account: AccountDep, svc: ServicesDep) -> dict[str, object]:
    simulation = _simulation(svc)
    async with svc.db.unit() as repo:
        user = await repo.users.find_by_phone(client_identity(account.id))
    try:
        test_call_id = await simulation.start(
            account_id=account.id,
            identity=client_identity(account.id),
            zone_name=user.timezone if user else None,
            mode=body.mode,
            scenario_id=body.scenario,
            twist=body.twist,
            previous_reference=body.previous_reference,
            test_call_id=str(body.id) if body.id else None,
        )
    except TestCallError as error:
        _fail(error)
        raise
    return {"id": test_call_id, "mode": body.mode.value}


@router.get("/{test_call_id}/events")
async def events(
    test_call_id: str, request: Request, account: AccountDep, svc: ServicesDep
) -> StreamingResponse:
    async with svc.db.session() as session:
        row = await session.get(TestCall, test_call_id)
    if row is None or row.account_id != account.id:
        fail(404, "not_found")
    return event_stream(request, svc.bus, test_call_topic(test_call_id))


@router.post("/{test_call_id}/command", status_code=204)
async def command(test_call_id: str, body: Command, account: AccountDep, svc: ServicesDep) -> None:
    try:
        await _simulation(svc).command(test_call_id, account.id, body.command)
    except TestCallError as error:
        _fail(error)


@router.post("/{test_call_id}/say", status_code=204)
async def say(test_call_id: str, body: Say, account: AccountDep, svc: ServicesDep) -> None:
    try:
        await _simulation(svc).say(test_call_id, account.id, body.text, body.to)
    except TestCallError as error:
        _fail(error)


@router.post("/{test_call_id}/end", status_code=204)
async def end(test_call_id: str, account: AccountDep, svc: ServicesDep) -> None:
    try:
        await _simulation(svc).end(test_call_id, "hung_up", account_id=account.id)
    except TestCallError as error:
        _fail(error)
