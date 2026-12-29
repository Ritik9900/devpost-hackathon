"""Repositories: the only code that touches the ORM. They return domain objects or small records.

Phone numbers and reference numbers are encrypted here on the way in and decrypted on the way out,
so no other layer handles ciphertext.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Result, delete, func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.crypto import FieldCipher, PhoneHasher
from app.db.models import (
    CallSession,
    Consent,
    FollowupJob,
    PromiseEvent,
    PromiseRow,
    User,
    new_id,
)
from app.domain.conversation import SessionKind
from app.domain.promise import (
    CLOSED,
    Action,
    Certainty,
    Kind,
    Party,
    Promise,
    Status,
)
from app.domain.scheduling import JobKind, JobStatus


def _affected(result: Result[Any]) -> int:
    """Rows changed by an UPDATE or DELETE."""
    return result.rowcount if isinstance(result, CursorResult) else 0


Clock = Callable[[], datetime]


# ---- records -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UserRecord:
    id: str
    timezone: str | None
    language: str
    memory_profile_id: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SessionRecord:
    id: str
    user_id: str
    call_sid: str
    relay_session_id: str | None
    kind: SessionKind
    state: str
    token_hash: str
    announced_at: datetime | None
    ended_at: datetime | None
    end_reason: str | None
    created_at: datetime
    test_call_id: str | None = None


@dataclass(frozen=True, slots=True)
class PromiseRecord:
    promise: Promise
    user_id: str
    session_id: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class JobRecord:
    id: str
    promise_id: str
    kind: JobKind
    run_at: datetime
    status: JobStatus
    attempt: int
    call_sid: str | None
    last_error: str | None
    dialed_at: datetime | None
    created_at: datetime


def _user(row: User) -> UserRecord:
    return UserRecord(row.id, row.timezone, row.language, row.memory_profile_id, row.created_at)


def _session(row: CallSession) -> SessionRecord:
    return SessionRecord(
        id=row.id,
        user_id=row.user_id,
        call_sid=row.call_sid,
        relay_session_id=row.relay_session_id,
        kind=SessionKind(row.kind),
        state=row.state,
        token_hash=row.token_hash,
        announced_at=row.announced_at,
        ended_at=row.ended_at,
        end_reason=row.end_reason,
        created_at=row.created_at,
        test_call_id=row.test_call_id,
    )


def _job(row: FollowupJob) -> JobRecord:
    return JobRecord(
        id=row.id,
        promise_id=row.promise_id,
        kind=JobKind(row.kind),
        run_at=row.run_at,
        status=JobStatus(row.status),
        attempt=row.attempt,
        call_sid=row.call_sid,
        last_error=row.last_error,
        dialed_at=row.dialed_at,
        created_at=row.created_at,
    )


# ---- users ---------------------------------------------------------------------------------


class UserRepository:
    def __init__(
        self, session: AsyncSession, cipher: FieldCipher, hasher: PhoneHasher, clock: Clock
    ) -> None:
        self._s = session
        self._cipher = cipher
        self._hasher = hasher
        self._clock = clock

    async def get(self, user_id: str) -> UserRecord | None:
        row = await self._s.get(User, user_id)
        return _user(row) if row else None

    async def find_by_phone(self, phone: str) -> UserRecord | None:
        row = await self._s.scalar(select(User).where(User.phone_hash == self._hasher.hash(phone)))
        return _user(row) if row else None

    async def get_or_create(self, phone: str, *, timezone: str | None) -> tuple[UserRecord, bool]:
        """Return (user, created). Safe against two calls arriving at once from one number."""
        existing = await self.find_by_phone(phone)
        if existing is not None:
            return existing, False
        row = User(
            id=new_id(),
            phone_hash=self._hasher.hash(phone),
            phone_encrypted=self._cipher.encrypt(phone),
            timezone=timezone,
            created_at=self._clock(),
        )
        try:
            async with self._s.begin_nested():
                self._s.add(row)
        except IntegrityError:
            found = await self.find_by_phone(phone)
            if found is None:
                raise
            return found, False
        return _user(row), True

    async def phone(self, user_id: str) -> str:
        row = await self._s.get(User, user_id)
        if row is None:
            raise LookupError("user not found")
        return self._cipher.decrypt(row.phone_encrypted)

    async def set_timezone(self, user_id: str, zone: str) -> None:
        await self._s.execute(update(User).where(User.id == user_id).values(timezone=zone))

    async def set_memory_profile(self, user_id: str, profile_id: str) -> None:
        await self._s.execute(
            update(User).where(User.id == user_id).values(memory_profile_id=profile_id)
        )

    async def delete(self, user_id: str) -> None:
        await self._s.execute(delete(User).where(User.id == user_id))


# ---- consents ------------------------------------------------------------------------------


class ConsentRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self._s = session
        self._clock = clock

    async def record(
        self, *, user_id: str, kind: str, granted: bool, script_version: str, call_sid: str | None
    ) -> None:
        self._s.add(
            Consent(
                id=new_id(),
                user_id=user_id,
                kind=kind,
                granted=granted,
                script_version=script_version,
                call_sid=call_sid,
                created_at=self._clock(),
            )
        )
        await self._s.flush()

    async def latest(self, user_id: str, kind: str) -> bool | None:
        """The current answer for this kind, or None if never asked."""
        row = await self._s.scalar(
            select(Consent.granted)
            .where(Consent.user_id == user_id, Consent.kind == kind)
            .order_by(Consent.created_at.desc(), Consent.id.desc())
            .limit(1)
        )
        return None if row is None else bool(row)

    async def has_any(self, user_id: str) -> bool:
        count = await self._s.scalar(
            select(func.count()).select_from(Consent).where(Consent.user_id == user_id)
        )
        return bool(count)


# ---- call sessions -------------------------------------------------------------------------


class CallSessionRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self._s = session
        self._clock = clock

    async def create(
        self,
        *,
        user_id: str,
        call_sid: str,
        kind: SessionKind,
        state: str,
        token_hash: str,
        test_call_id: str | None = None,
    ) -> str:
        row = CallSession(
            id=new_id(),
            user_id=user_id,
            call_sid=call_sid,
            kind=kind.value,
            state=state,
            token_hash=token_hash,
            test_call_id=test_call_id,
            created_at=self._clock(),
        )
        self._s.add(row)
        await self._s.flush()
        return row.id

    async def get(self, session_id: str) -> SessionRecord | None:
        row = await self._s.get(CallSession, session_id)
        return _session(row) if row else None

    async def get_by_call_sid(self, call_sid: str) -> SessionRecord | None:
        row = await self._s.scalar(select(CallSession).where(CallSession.call_sid == call_sid))
        return _session(row) if row else None

    async def bind_relay(self, session_id: str, relay_session_id: str) -> bool:
        """Record the relay session on first connect. False if another one already took it."""
        result = await self._s.execute(
            update(CallSession)
            .where(CallSession.id == session_id, CallSession.relay_session_id.is_(None))
            .values(relay_session_id=relay_session_id)
        )
        return _affected(result) == 1

    async def set_state(self, session_id: str, state: str) -> None:
        await self._s.execute(
            update(CallSession).where(CallSession.id == session_id).values(state=state)
        )

    async def set_kind(self, session_id: str, kind: SessionKind) -> None:
        await self._s.execute(
            update(CallSession).where(CallSession.id == session_id).values(kind=kind.value)
        )

    async def mark_announced(self, session_id: str, at: datetime) -> None:
        await self._s.execute(
            update(CallSession).where(CallSession.id == session_id).values(announced_at=at)
        )

    async def end(self, session_id: str, *, reason: str, at: datetime) -> bool:
        """End the session once. True if this call ended it, False if it had already ended."""
        result = await self._s.execute(
            update(CallSession)
            .where(CallSession.id == session_id, CallSession.ended_at.is_(None))
            .values(ended_at=at, end_reason=reason, state="ENDED")
        )
        return _affected(result) == 1

    async def count_since(self, user_id: str, *, since: datetime, kinds: Sequence[str]) -> int:
        count = await self._s.scalar(
            select(func.count())
            .select_from(CallSession)
            .where(
                CallSession.user_id == user_id,
                CallSession.created_at >= since,
                CallSession.kind.in_(kinds),
            )
        )
        return int(count or 0)

    async def delete_practice_before(self, cutoff: datetime) -> int:
        result = await self._s.execute(
            delete(CallSession).where(
                CallSession.kind == SessionKind.PRACTICE.value, CallSession.created_at < cutoff
            )
        )
        return _affected(result)


# ---- promises ------------------------------------------------------------------------------


class PromiseRepository:
    def __init__(self, session: AsyncSession, cipher: FieldCipher, clock: Clock) -> None:
        self._s = session
        self._cipher = cipher
        self._clock = clock

    def _promise(self, row: PromiseRow) -> Promise:
        reference = (
            self._cipher.decrypt(row.reference_encrypted) if row.reference_encrypted else None
        )
        return Promise(
            id=row.id,
            party=Party(row.party),
            kind=Kind(row.kind),
            action=Action(row.action),
            what=row.what,
            certainty=Certainty(row.certainty),
            company=row.company,
            success_test=row.success_test,
            expected_detail=row.expected_detail,
            amount_minor=row.amount_minor,
            currency=row.currency,
            due_text=row.due_text,
            due_at=row.due_at,
            due_has_time=row.due_has_time,
            reference=reference,
            rep_first_name=row.rep_first_name,
            conditions=row.conditions,
            status=Status(row.status),
            replaces_id=row.replaces_promise_id,
        )

    def _record(self, row: PromiseRow) -> PromiseRecord:
        return PromiseRecord(
            self._promise(row), row.user_id, row.session_id, row.created_at, row.updated_at
        )

    def _fill(self, row: PromiseRow, promise: Promise) -> None:
        row.company = promise.company
        row.party = promise.party.value
        row.kind = promise.kind.value
        row.action = promise.action.value
        row.what = promise.what
        row.success_test = promise.success_test
        row.expected_detail = promise.expected_detail
        row.amount_minor = promise.amount_minor
        row.currency = promise.currency
        row.due_text = promise.due_text
        row.due_at = promise.due_at
        row.due_has_time = promise.due_has_time
        row.reference_encrypted = (
            self._cipher.encrypt(promise.reference) if promise.reference else None
        )
        row.rep_first_name = promise.rep_first_name
        row.conditions = promise.conditions
        row.certainty = promise.certainty.value
        row.replaces_promise_id = promise.replaces_id

    async def get(self, promise_id: str) -> PromiseRecord | None:
        row = await self._s.get(PromiseRow, promise_id)
        return self._record(row) if row else None

    async def list_for_session(self, session_id: str) -> list[Promise]:
        rows = await self._s.scalars(
            select(PromiseRow)
            .where(PromiseRow.session_id == session_id)
            .order_by(PromiseRow.created_at, PromiseRow.id)
        )
        return [self._promise(row) for row in rows]

    async def save_all(self, *, session_id: str, user_id: str, promises: Sequence[Promise]) -> None:
        """Insert new promises and update the content of existing ones.

        Status is set only on insert: afterwards it changes through its own transitions (read
        back, due, outcome), so a later save from stale copies cannot undo them. Closed promises
        are left as they are.
        """
        ids = [p.id for p in promises]
        existing = {
            row.id: row
            for row in await self._s.scalars(select(PromiseRow).where(PromiseRow.id.in_(ids)))
        }
        now = self._clock()
        for promise in promises:
            row = existing.get(promise.id)
            if row is None:
                row = PromiseRow(
                    id=promise.id,
                    user_id=user_id,
                    session_id=session_id,
                    status=promise.status.value,
                    created_at=now,
                )
                self._s.add(row)
            elif Status(row.status) in CLOSED:
                continue
            self._fill(row, promise)
            row.updated_at = now
        await self._s.flush()

    async def add_event(self, promise_id: str, kind: str, data: dict[str, Any]) -> None:
        self._s.add(
            PromiseEvent(
                id=new_id(), promise_id=promise_id, type=kind, data=data, created_at=self._clock()
            )
        )

    async def has_event(self, promise_id: str, kind: str) -> bool:
        count = await self._s.scalar(
            select(func.count())
            .select_from(PromiseEvent)
            .where(PromiseEvent.promise_id == promise_id, PromiseEvent.type == kind)
        )
        return bool(count)

    async def mark_read_back(self, promise_ids: Sequence[str], at: datetime) -> None:
        await self._s.execute(
            update(PromiseRow)
            .where(PromiseRow.id.in_(promise_ids), PromiseRow.status == Status.HEARD.value)
            .values(status=Status.READ_BACK.value, read_back_at=at, updated_at=at)
        )

    async def set_status(self, promise_id: str, status: Status) -> None:
        await self._s.execute(
            update(PromiseRow)
            .where(PromiseRow.id == promise_id)
            .values(status=status.value, updated_at=self._clock())
        )

    async def delete_for_session(self, session_id: str) -> None:
        await self._s.execute(delete(PromiseRow).where(PromiseRow.session_id == session_id))

    async def create_linked(
        self, original: PromiseRecord, *, session_id: str, due_at: datetime, has_time: bool
    ) -> str:
        """A new promise reported by the user, linked to the original. The original is unchanged."""
        source = original.promise
        promise = Promise(
            id=new_id(),
            party=source.party,
            kind=source.kind,
            action=source.action,
            what=source.what,
            certainty=source.certainty,
            company=source.company,
            success_test=source.success_test,
            expected_detail=source.expected_detail,
            amount_minor=source.amount_minor,
            currency=source.currency,
            due_at=due_at,
            due_has_time=has_time,
            reference=source.reference,
            status=Status.HEARD,
            replaces_id=source.id,
        )
        await self.save_all(session_id=session_id, user_id=original.user_id, promises=[promise])
        return promise.id

    async def closed_without_event(self, event_type: str, *, limit: int) -> list[PromiseRecord]:
        synced = select(PromiseEvent.promise_id).where(PromiseEvent.type == event_type)
        rows = await self._s.scalars(
            select(PromiseRow)
            .where(
                PromiseRow.status.in_(
                    [s.value for s in (Status.KEPT, Status.PARTIAL, Status.BROKEN)]
                ),
                PromiseRow.id.not_in(synced),
            )
            .order_by(PromiseRow.updated_at)
            .limit(limit)
        )
        return [self._record(row) for row in rows]

    async def delete_closed_before(self, cutoff: datetime) -> int:
        result = await self._s.execute(
            delete(PromiseRow).where(
                PromiseRow.status.in_([s.value for s in CLOSED]), PromiseRow.updated_at < cutoff
            )
        )
        return _affected(result)

    async def ids_for_user(self, user_id: str) -> list[str]:
        return list(
            await self._s.scalars(select(PromiseRow.id).where(PromiseRow.user_id == user_id))
        )


# ---- follow-up jobs ------------------------------------------------------------------------


class JobRepository:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self._s = session
        self._clock = clock

    async def create(
        self, *, promise_id: str, kind: JobKind, run_at: datetime, attempt: int = 1
    ) -> str:
        row = FollowupJob(
            id=new_id(),
            promise_id=promise_id,
            kind=kind.value,
            run_at=run_at,
            status=JobStatus.SCHEDULED.value,
            attempt=attempt,
            created_at=self._clock(),
            updated_at=self._clock(),
        )
        self._s.add(row)
        await self._s.flush()
        return row.id

    async def get(self, job_id: str) -> JobRecord | None:
        row = await self._s.get(FollowupJob, job_id)
        return _job(row) if row else None

    async def get_by_call_sid(self, call_sid: str) -> JobRecord | None:
        row = await self._s.scalar(select(FollowupJob).where(FollowupJob.call_sid == call_sid))
        return _job(row) if row else None

    async def claim_due(self, now: datetime, *, limit: int) -> list[JobRecord]:
        """Lock due jobs. Two workers never get the same job (FOR UPDATE SKIP LOCKED)."""
        rows = await self._s.scalars(
            select(FollowupJob)
            .where(
                FollowupJob.status == JobStatus.SCHEDULED.value,
                FollowupJob.run_at <= now,
            )
            .order_by(FollowupJob.run_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return [_job(row) for row in rows]

    async def stale_dialing(self, *, older_than: datetime, limit: int) -> list[JobRecord]:
        rows = await self._s.scalars(
            select(FollowupJob)
            .where(
                FollowupJob.status == JobStatus.DIALING.value,
                FollowupJob.updated_at < older_than,
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return [_job(row) for row in rows]

    async def transition(
        self,
        job_id: str,
        *,
        to: JobStatus,
        from_: Sequence[JobStatus],
        call_sid: str | None = None,
        last_error: str | None = None,
        dialed_at: datetime | None = None,
        run_at: datetime | None = None,
    ) -> bool:
        """Move a job only from one of the expected statuses. False if it was elsewhere."""
        values: dict[str, Any] = {"status": to.value, "updated_at": self._clock()}
        if call_sid is not None:
            values["call_sid"] = call_sid
        if last_error is not None:
            values["last_error"] = last_error
        if dialed_at is not None:
            values["dialed_at"] = dialed_at
        if run_at is not None:
            values["run_at"] = run_at
        result = await self._s.execute(
            update(FollowupJob)
            .where(FollowupJob.id == job_id, FollowupJob.status.in_([s.value for s in from_]))
            .values(**values)
        )
        return _affected(result) == 1

    async def cancel_scheduled(self, promise_ids: Sequence[str]) -> int:
        if not promise_ids:
            return 0
        result = await self._s.execute(
            update(FollowupJob)
            .where(
                FollowupJob.promise_id.in_(promise_ids),
                FollowupJob.status == JobStatus.SCHEDULED.value,
            )
            .values(status=JobStatus.CANCELLED.value, updated_at=self._clock())
        )
        return _affected(result)

    async def count_dialed_since(self, since: datetime, *, user_id: str | None = None) -> int:
        query = select(func.count()).select_from(FollowupJob).where(FollowupJob.dialed_at >= since)
        if user_id is not None:
            query = query.join(PromiseRow, PromiseRow.id == FollowupJob.promise_id).where(
                PromiseRow.user_id == user_id
            )
        return int(await self._s.scalar(query) or 0)

    async def has_active_job(self, promise_id: str) -> bool:
        """A call for this promise is being dialled or is in progress."""
        count = await self._s.scalar(
            select(func.count())
            .select_from(FollowupJob)
            .where(
                FollowupJob.promise_id == promise_id,
                FollowupJob.status.in_([JobStatus.DIALING.value, JobStatus.IN_PROGRESS.value]),
            )
        )
        return bool(count)

    async def has_open_job(self, promise_id: str) -> bool:
        count = await self._s.scalar(
            select(func.count())
            .select_from(FollowupJob)
            .where(
                FollowupJob.promise_id == promise_id,
                FollowupJob.status.in_(
                    [
                        JobStatus.SCHEDULED.value,
                        JobStatus.DIALING.value,
                        JobStatus.IN_PROGRESS.value,
                    ]
                ),
            )
        )
        return bool(count)


class Repositories:
    """One transaction's worth of repositories."""

    def __init__(
        self, session: AsyncSession, *, cipher: FieldCipher, hasher: PhoneHasher, clock: Clock
    ) -> None:
        self.session = session
        self.users = UserRepository(session, cipher, hasher, clock)
        self.consents = ConsentRepository(session, clock)
        self.sessions = CallSessionRepository(session, clock)
        self.promises = PromiseRepository(session, cipher, clock)
        self.jobs = JobRepository(session, clock)
