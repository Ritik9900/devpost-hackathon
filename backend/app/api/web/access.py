"""F13 for phone callers: request a code by phone call, enter it, then read your promises."""

from typing import Annotated

import phonenumbers
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import Services, ServicesDep
from app.api.web.common import (
    ACCESS_COOKIE,
    clear_cookie,
    client_ip,
    fail,
    require_fetch,
    set_cookie,
)
from app.db.crypto import PhoneHasher
from app.services.access import AccessCodes

router = APIRouter(prefix="/api/access", dependencies=[Depends(require_fetch)])
COOKIE_PATH = "/api/access"


class CodeRequest(BaseModel):
    phone: Annotated[str, Field(min_length=4, max_length=32)]


class CodeCheck(BaseModel):
    phone: Annotated[str, Field(min_length=4, max_length=32)]
    code: Annotated[str, Field(pattern=r"^\s*\d{6}\s*$")]


def _codes(svc: Services) -> AccessCodes:
    return AccessCodes(
        svc.db,
        caller=svc.calls,
        hasher=PhoneHasher(svc.settings.phone_hash_key.get_secret_value()),
        allowed_countries=svc.settings.callback_countries,
    )


def _e164(phone: str) -> str:
    """Accept "+1 212 555 0100" or "(212) 555-0100" (taken as US). Refuse anything else."""
    try:
        number = phonenumbers.parse(phone, "US")
    except phonenumbers.NumberParseException:
        fail(422, "bad-number")
    if not phonenumbers.is_valid_number(number):
        fail(422, "bad-number")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


@router.post("/request", status_code=202)
async def request_code(body: CodeRequest, request: Request, svc: ServicesDep) -> dict[str, str]:
    phone = _e164(body.phone)
    throttles = svc.throttles
    if not throttles.code_by_ip.allow(client_ip(request)) or not throttles.code_by_phone.allow(
        phone
    ):
        fail(429, "too-many-attempts")
    await _codes(svc).request(phone)
    # The same reply whether or not the number is known.
    return {"status": "If this number uses the service, we're calling it with a code now."}


@router.post("/verify")
async def verify(
    body: CodeCheck, request: Request, response: Response, svc: ServicesDep
) -> dict[str, bool]:
    phone = _e164(body.phone)
    if not svc.throttles.verify.allow(f"{client_ip(request)}:{phone}"):
        fail(429, "too-many-attempts")
    verified = await _codes(svc).verify(phone, body.code)
    if verified is None:
        fail(401, "wrong-code")
    set_cookie(
        response, svc, ACCESS_COOKIE, verified.token, max_age=verified.expires_in, path=COOKIE_PATH
    )
    return {"ok": True}


@router.get("/promises")
async def promises(request: Request, svc: ServicesDep) -> dict[str, object]:
    found = await _codes(svc).promises(request.cookies.get(ACCESS_COOKIE, ""))
    if found is None:
        fail(401, "code-needed")
    return {"promises": found}


@router.post("/logout", status_code=204)
async def log_out(response: Response, svc: ServicesDep) -> Response:
    clear_cookie(response, svc, ACCESS_COOKIE, path=COOKIE_PATH)
    response.status_code = 204
    return response
