"""Cookies, sign-in checks, CSRF protection and server-sent events for the website API."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, NoReturn

from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from app.api.deps import Services, ServicesDep
from app.services.accounts import AccountView
from app.services.events import EventBus

SESSION_COOKIE = "witness_session"
ACCESS_COOKIE = "witness_access"
PING_SECONDS = 15.0


def fail(status: int, code: str) -> NoReturn:
    """An error the website maps to words: {"error": code}."""
    raise HTTPException(status_code=status, detail={"error": code})


async def require_fetch(request: Request) -> None:
    """CSRF guard for state-changing requests.

    A cross-site form cannot set this header, and a cross-site script cannot send it without a
    CORS preflight that only the configured origins pass.
    """
    changes_state = request.method in ("POST", "PUT", "PATCH", "DELETE")
    if changes_state and request.headers.get("X-Requested-With") != "fetch":
        fail(403, "missing-header")


def set_cookie(
    response: Response, svc: Services, name: str, value: str, *, max_age: int, path: str
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path=path,
        httponly=True,
        secure=svc.settings.session_cookie_secure,
        samesite="lax",
    )


def clear_cookie(response: Response, svc: Services, name: str, *, path: str) -> None:
    response.delete_cookie(
        name, path=path, httponly=True, secure=svc.settings.session_cookie_secure, samesite="lax"
    )


async def optional_account(request: Request, svc: ServicesDep) -> AccountView | None:
    return await svc.accounts.from_token(request.cookies.get(SESSION_COOKIE, ""))


async def current_account(
    account: Annotated[AccountView | None, Depends(optional_account)],
) -> AccountView:
    if account is None:
        fail(401, "signed-out")
    return account


async def admin_account(account: Annotated[AccountView, Depends(current_account)]) -> AccountView:
    if not account.is_admin:
        fail(403, "not-admin")
    return account


AccountDep = Annotated[AccountView, Depends(current_account)]
AdminDep = Annotated[AccountView, Depends(admin_account)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def event_stream(request: Request, bus: EventBus, topic: str) -> StreamingResponse:
    """Server-sent events for one topic, with a comment line every 15 s to keep proxies open."""

    async def lines() -> AsyncIterator[str]:
        async with bus.subscribe(topic) as queue:
            yield ": connected\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=PING_SECONDS)
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield f"data: {json.dumps(event, separators=(',', ':'))}\n\n"

    return StreamingResponse(
        lines(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


# Why a follow-up cannot be placed now. The website shows each in words.
FOLLOW_UP_REFUSALS = {
    "not_found": 404,
    "closed": 409,
    "not_checkable": 409,
    "already_calling": 409,
    "no_consent": 409,
    "callbacks_disabled": 503,
    "country_not_allowed": 409,
    "no_time_zone": 409,
    "outside_hours": 409,
    "too_many_attempts": 429,
    "daily_cap": 429,
    "number_daily_cap": 429,
}


def follow_up_failed(refusal: str) -> NoReturn:
    fail(FOLLOW_UP_REFUSALS.get(refusal, 409), refusal)
