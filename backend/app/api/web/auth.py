"""Sign up, log in, log out and who am I. The session lives in an HttpOnly cookie."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import ServicesDep
from app.api.web.common import (
    SESSION_COOKIE,
    AccountDep,
    clear_cookie,
    client_ip,
    fail,
    require_fetch,
    set_cookie,
)
from app.services.accounts import AccountError, AccountView, normalise_email

router = APIRouter(prefix="/api/auth", dependencies=[Depends(require_fetch)])


class Credentials(BaseModel):
    email: Annotated[str, Field(max_length=254)]
    password: Annotated[str, Field(max_length=1024)]


def user_json(account: AccountView) -> dict[str, object]:
    return {"id": account.id, "email": account.email, "isAdmin": account.is_admin}


@router.post("/signup", status_code=201)
async def sign_up(
    body: Credentials, request: Request, response: Response, svc: ServicesDep
) -> dict[str, object]:
    if not svc.throttles.sign_up.allow(client_ip(request)):
        fail(429, "too-many-attempts")
    try:
        account, token = await svc.accounts.sign_up(body.email, body.password)
    except AccountError as error:
        fail(409 if error.code == "email-taken" else 422, error.code)
    set_cookie(
        response, svc, SESSION_COOKIE, token, max_age=svc.settings.session_days * 86400, path="/api"
    )
    return {"user": user_json(account)}


@router.post("/login")
async def log_in(
    body: Credentials, request: Request, response: Response, svc: ServicesDep
) -> dict[str, object]:
    keys = (f"ip:{client_ip(request)}", f"email:{normalise_email(body.email)}")
    if not all(svc.throttles.log_in.allow(key) for key in keys):
        fail(429, "too-many-attempts")
    try:
        account, token = await svc.accounts.log_in(body.email, body.password)
    except AccountError as error:
        fail(401, error.code)
    set_cookie(
        response, svc, SESSION_COOKIE, token, max_age=svc.settings.session_days * 86400, path="/api"
    )
    return {"user": user_json(account)}


@router.post("/logout", status_code=204)
async def log_out(request: Request, response: Response, svc: ServicesDep) -> Response:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await svc.accounts.log_out(token)
    clear_cookie(response, svc, SESSION_COOKIE, path="/api")
    response.status_code = 204
    return response


@router.get("/me")
async def me(account: AccountDep) -> dict[str, object]:
    return {"user": user_json(account)}
