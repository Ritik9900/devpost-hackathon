"""Website accounts: Argon2id password hashes and random session tokens stored only as hashes."""

import asyncio
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.database import Database
from app.db.models import Account, WebSession, new_id
from app.services.clock import WallClock, utc_now

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_hasher = PasswordHasher()
# Checked when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


class AccountError(Exception):
    """email-taken, wrong-details or invalid, matching the website's error codes."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class AccountView:
    id: str
    email: str
    is_admin: bool


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalise_email(email: str) -> str:
    return email.strip().lower()


def valid_email(email: str) -> bool:
    return len(email) <= 254 and bool(_EMAIL.fullmatch(email))


class Accounts:
    def __init__(
        self,
        db: Database,
        *,
        admin_emails: frozenset[str],
        session_days: int,
        clock: WallClock = utc_now,
    ) -> None:
        self._db = db
        self._admins = admin_emails
        self._session_length = timedelta(days=session_days)
        self._clock = clock

    def _view(self, account: Account) -> AccountView:
        return AccountView(account.id, account.email, account.email in self._admins)

    async def sign_up(self, email: str, password: str) -> tuple[AccountView, str]:
        address = normalise_email(email)
        if (
            not valid_email(address)
            or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH
        ):
            raise AccountError("invalid")
        password_hash = await asyncio.to_thread(_hasher.hash, password)
        account = Account(
            id=new_id(), email=address, password_hash=password_hash, created_at=self._clock()
        )
        try:
            async with self._db.session() as session:
                session.add(account)
        except IntegrityError as error:
            raise AccountError("email-taken") from error
        return self._view(account), await self._start_session(account.id)

    async def log_in(self, email: str, password: str) -> tuple[AccountView, str]:
        address = normalise_email(email)
        async with self._db.session() as session:
            account = await session.scalar(select(Account).where(Account.email == address))
        stored = account.password_hash if account else _DUMMY_HASH
        try:
            await asyncio.to_thread(_hasher.verify, stored, password[:MAX_PASSWORD_LENGTH])
        except (VerificationError, InvalidHashError) as error:
            raise AccountError("wrong-details") from error
        if account is None:
            raise AccountError("wrong-details")
        return self._view(account), await self._start_session(account.id)

    async def _start_session(self, account_id: str) -> str:
        token = secrets.token_urlsafe(32)
        now = self._clock()
        async with self._db.session() as session:
            session.add(
                WebSession(
                    id=new_id(),
                    account_id=account_id,
                    token_hash=_token_hash(token),
                    expires_at=now + self._session_length,
                    created_at=now,
                )
            )
        return token

    async def from_token(self, token: str) -> AccountView | None:
        if not token:
            return None
        async with self._db.session() as session:
            row = await session.scalar(
                select(WebSession).where(WebSession.token_hash == _token_hash(token))
            )
            if row is None or row.expires_at <= self._clock():
                return None
            account = await session.get(Account, row.account_id)
        return self._view(account) if account else None

    async def log_out(self, token: str) -> None:
        async with self._db.session() as session:
            await session.execute(
                delete(WebSession).where(WebSession.token_hash == _token_hash(token))
            )
