"""F13: a read-only page of a caller's promises, behind a one-time code read out on a call.

The code is spoken on a call to the number, because caller ID can be faked but a ring-back reaches
the real line (AGENTS.md 10). Only numbers that agreed to callbacks are called, within calling
hours, and the reply never says whether a number is known.
"""

import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, timedelta
from typing import Any, Protocol

from sqlalchemy import delete, select

from app.db.crypto import PhoneHasher, token_hash
from app.db.database import Database
from app.db.models import AccessCode, CallSession, PromiseRow, new_id
from app.domain.limits import ConsentKind
from app.domain.phones import country_of, is_client_identity
from app.domain.promise import Status
from app.domain.scheduling import in_call_window, zone_of
from app.integrations.twilio.calls import CallError
from app.observability.log import log_event
from app.services.clock import WallClock, utc_now

CODE_LENGTH = 6
CODE_LIFETIME = timedelta(minutes=10)
TOKEN_LIFETIME = timedelta(minutes=30)
MAX_ATTEMPTS = 5


class CodeCaller(Protocol):
    async def place_code_call(self, *, to: str, code: str) -> str: ...


@dataclass(frozen=True, slots=True)
class Verified:
    token: str
    expires_in: int


class AccessCodes:
    def __init__(
        self,
        db: Database,
        *,
        caller: CodeCaller | None,
        hasher: PhoneHasher,
        allowed_countries: frozenset[str],
        clock: WallClock = utc_now,
    ) -> None:
        self._db = db
        self._caller = caller
        self._hasher = hasher
        self._countries = allowed_countries
        self._clock = clock

    def _code_hash(self, row_id: str, code: str) -> str:
        return self._hasher.hash(f"access:{row_id}:{code}")

    async def request(self, phone: str) -> None:
        """Ring the number with a code if it may be called. Says nothing either way."""
        if (
            self._caller is None
            or is_client_identity(phone)
            or country_of(phone) not in self._countries
        ):
            return
        now = self._clock()
        async with self._db.unit() as repo:
            user = await repo.users.find_by_phone(phone)
            if (
                user is None
                or await repo.consents.latest(user.id, ConsentKind.CALLBACK) is not True
            ):
                return
            zone = zone_of(user.timezone)
            if zone is None or not in_call_window(now.astimezone(zone)):
                return
            await repo.session.execute(delete(AccessCode).where(AccessCode.user_id == user.id))
            code = "".join(str(secrets.randbelow(10)) for _ in range(CODE_LENGTH))
            row_id = new_id()
            repo.session.add(
                AccessCode(
                    id=row_id,
                    user_id=user.id,
                    code_hash=self._code_hash(row_id, code),
                    expires_at=now + CODE_LIFETIME,
                    attempts=0,
                    created_at=now,
                )
            )
        try:
            await self._caller.place_code_call(to=phone, code=code)
        except CallError as error:
            log_event("access_code_call_failed", error=str(error))
            return
        log_event("access_code_sent")

    async def verify(self, phone: str, code: str) -> Verified | None:
        now = self._clock()
        async with self._db.unit() as repo:
            user = await repo.users.find_by_phone(phone)
            if user is None:
                return None
            row = await repo.session.scalar(
                select(AccessCode)
                .where(AccessCode.user_id == user.id, AccessCode.token_hash.is_(None))
                .order_by(AccessCode.created_at.desc())
                .limit(1)
            )
            if row is None or row.expires_at <= now or row.attempts >= MAX_ATTEMPTS:
                return None
            row.attempts += 1
            if not hmac.compare_digest(row.code_hash, self._code_hash(row.id, code.strip())):
                return None
            token = secrets.token_urlsafe(32)
            row.token_hash = token_hash(token)
            row.token_expires_at = now + TOKEN_LIFETIME
            row.expires_at = now  # the code cannot be used again
        return Verified(token, int(TOKEN_LIFETIME.total_seconds()))

    async def promises(self, token: str) -> list[dict[str, Any]] | None:
        """The caller's promises, newest first, or None when the token is not valid."""
        if not token:
            return None
        now = self._clock()
        async with self._db.unit() as repo:
            row = await repo.session.scalar(
                select(AccessCode).where(AccessCode.token_hash == token_hash(token))
            )
            if row is None or row.token_expires_at is None or row.token_expires_at <= now:
                return None
            session_ids = list(
                await repo.session.scalars(
                    select(CallSession.id)
                    .join(PromiseRow, PromiseRow.session_id == CallSession.id)
                    .where(CallSession.user_id == row.user_id)
                    .group_by(CallSession.id, CallSession.created_at)
                    .order_by(CallSession.created_at.desc())
                    .limit(20)
                )
            )
            promises = [p for sid in session_ids for p in await repo.promises.list_for_session(sid)]
        return [
            {
                "id": p.id,
                "kind": p.kind.value,
                "party": p.party.value,
                "what": p.what,
                "company": p.company,
                "conditions": p.conditions,
                "amountMinor": p.amount_minor,
                "currency": p.currency,
                "due": (
                    {"at": p.due_at.astimezone(UTC).isoformat(), "hasTime": p.due_has_time}
                    if p.due_at
                    else None
                ),
                "reference": p.reference,
                "status": p.status.value,
                "hedged": p.certainty.value == "hedged",
            }
            for p in promises
            if p.status is not Status.CANCELLED
        ]
