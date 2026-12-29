"""Read models for the website: an account's promises, and the admin dashboard's metadata.

The dashboard lists states, kinds, counts and times only. It never shows what anyone said, phone
numbers or reference numbers, because real callers appear in it too.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from app.db.database import Database
from app.db.models import Account, CallSession, FollowupJob, PromiseRow, TestCall
from app.domain.conversation import SessionKind
from app.domain.phones import is_client_identity
from app.domain.promise import CLOSED, Kind, Party, Promise, Status
from app.domain.scheduling import ACTIVE_JOB_STATUSES, JobStatus
from app.observability.log import log_event
from app.services.clock import WallClock, utc_now
from app.services.simulation import notes_payload

_OUTCOMES = {Status.KEPT: "kept", Status.PARTIAL: "partial", Status.BROKEN: "broken"}
_OPEN_JOBS = [s.value for s in (JobStatus.SCHEDULED, *ACTIVE_JOB_STATUSES)]


def _iso(moment: datetime | None) -> str | None:
    return moment.astimezone(UTC).isoformat() if moment else None


def _main_promise(promises: list[Promise]) -> Promise | None:
    return next(
        (p for p in promises if p.kind is Kind.COMMITMENT and p.party is Party.COMPANY),
        promises[0] if promises else None,
    )


class AccountPromises:
    """One record per test call, shaped like the website's `PromiseRecord`."""

    def __init__(self, db: Database, *, clock: WallClock = utc_now) -> None:
        self._db = db
        self._clock = clock

    async def _sessions(self, account_id: str, test_call_id: str | None = None) -> list[Any]:
        query = (
            select(CallSession, TestCall)
            .join(TestCall, TestCall.id == CallSession.test_call_id)
            .where(TestCall.account_id == account_id, CallSession.kind == SessionKind.WITNESS.value)
            .order_by(CallSession.created_at.desc())
            .limit(50)
        )
        if test_call_id is not None:
            query = query.where(TestCall.id == test_call_id)
        async with self._db.session() as session:
            return list((await session.execute(query)).all())

    async def list(self, account_id: str) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        now = self._clock()
        for call_session, test_call in await self._sessions(account_id):
            async with self._db.unit() as repo:
                promises = await repo.promises.list_for_session(call_session.id)
            main = _main_promise(promises)
            notes = notes_payload(promises, None)
            if main is None or notes is None:
                continue
            async with self._db.session() as session:
                job = await session.scalar(
                    select(FollowupJob)
                    .where(FollowupJob.promise_id == main.id)
                    .order_by(FollowupJob.created_at.desc())
                    .limit(1)
                )
                read_back = await session.scalar(
                    select(func.count())
                    .select_from(PromiseRow)
                    .where(
                        PromiseRow.session_id == call_session.id,
                        PromiseRow.read_back_at.is_not(None),
                    )
                )
            open_job = job if job is not None and job.status in _OPEN_JOBS else None
            ring_at = (
                job.run_at
                if job is not None and job.status == JobStatus.SCHEDULED.value and job.run_at > now
                else None
            )
            heard = "I heard the promise" + (" and read it back" if read_back else "") + "."
            history = [{"at": _iso(call_session.created_at), "hasTime": False, "text": heard}]
            records.append(
                {
                    "id": test_call.id,
                    "scenarioId": test_call.scenario,
                    "notes": notes,
                    "status": _OUTCOMES.get(main.status, "waiting"),
                    "told": None,
                    "checkAt": _iso(open_job.run_at if open_job else None),
                    "ringAt": _iso(ring_at),
                    "missedCall": main.status is Status.UNREACHED,
                    "calledAt": _iso(call_session.created_at),
                    "createdAt": _iso(call_session.created_at),
                    "history": history,
                }
            )
        return records

    async def delete(self, account_id: str, test_call_id: str | None = None) -> int:
        """Delete the promises of one test call, or all of them, and cancel their follow-ups."""
        deleted = 0
        for call_session, _ in await self._sessions(account_id, test_call_id):
            async with self._db.unit() as repo:
                ids = [p.id for p in await repo.promises.list_for_session(call_session.id)]
                await repo.jobs.cancel_scheduled(ids)
                await repo.promises.delete_for_session(call_session.id)
            deleted += len(ids)
        return deleted

    async def cancel_followups(self, account_id: str, test_call_id: str) -> None:
        for call_session, _ in await self._sessions(account_id, test_call_id):
            async with self._db.unit() as repo:
                ids = [p.id for p in await repo.promises.list_for_session(call_session.id)]
                await repo.jobs.cancel_scheduled(ids)

    async def main_promise(self, account_id: str, test_call_id: str) -> str | None:
        """The company's commitment from this account's test call: the one a call checks."""
        for call_session, _ in await self._sessions(account_id, test_call_id):
            async with self._db.unit() as repo:
                main = _main_promise(await repo.promises.list_for_session(call_session.id))
            if main is not None:
                return main.id
        return None

    async def test_call_of_promise(self, promise_id: str) -> tuple[str, str] | None:
        """(test call id, scenario) for a promise heard on a test call."""
        async with self._db.session() as session:
            row = (
                await session.execute(
                    select(TestCall.id, TestCall.scenario)
                    .join(CallSession, CallSession.test_call_id == TestCall.id)
                    .join(PromiseRow, PromiseRow.session_id == CallSession.id)
                    .where(PromiseRow.id == promise_id)
                )
            ).first()
        return (row[0], row[1]) if row else None


RECENTLY_CLOSED = timedelta(days=7)
_FINISHED_JOBS = {JobStatus.DONE.value, JobStatus.FAILED.value, JobStatus.UNREACHED.value}


def mask_phone(phone: str) -> str:
    """ "+12125550100" -> "+1 ••• ••• 0100": enough to tell callers apart, not to dial them."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return f"+{digits[:1]} ••• ••• {digits[-4:]}" if len(digits) >= 8 else "•••"


def mask_reference(reference: str | None) -> str | None:
    if not reference:
        return None
    return "••" + reference[-2:] if len(reference) > 2 else "••"


class AdminViews:
    def __init__(
        self,
        db: Database,
        *,
        clock: WallClock = utc_now,
        simulated_number: str | None = None,
    ) -> None:
        self._db = db
        self._clock = clock
        self._simulated = simulated_number

    async def followups(self, limit: int = 300) -> list[dict[str, Any]]:
        """Per person: what to follow up and when. Phone numbers are masked; real callers'
        references show only their last two characters. Each view is recorded in the logs."""
        since = self._clock() - RECENTLY_CLOSED
        open_statuses = [s.value for s in Status if s not in CLOSED]
        async with self._db.session() as session:
            rows = (
                await session.execute(
                    select(
                        PromiseRow.id,
                        PromiseRow.user_id,
                        PromiseRow.session_id,
                        CallSession.test_call_id,
                    )
                    .join(CallSession, CallSession.id == PromiseRow.session_id)
                    .where(
                        (PromiseRow.status.in_(open_statuses)) | (PromiseRow.updated_at >= since)
                    )
                    .order_by(PromiseRow.created_at.desc())
                    .limit(limit)
                )
            ).all()
            promise_ids = [row.id for row in rows]
            jobs = list(
                await session.scalars(
                    select(FollowupJob)
                    .where(FollowupJob.promise_id.in_(promise_ids))
                    .order_by(FollowupJob.created_at.desc())
                )
            )
            accounts = {
                account.id.replace("-", ""): account.email
                for account in await session.scalars(select(Account))
            }
        wanted = {row.id: row for row in rows}
        people: dict[str, dict[str, Any]] = {}
        promises: dict[str, list[dict[str, Any]]] = {}
        async with self._db.unit() as repo:
            for session_id in dict.fromkeys(row.session_id for row in rows):
                for promise in await repo.promises.list_for_session(session_id):
                    row = wanted.get(promise.id)
                    if row is None:
                        continue
                    if row.user_id not in people:
                        user = await repo.users.get(row.user_id)
                        identity = await repo.users.phone(row.user_id)
                        zone = user.timezone if user else None
                        people[row.user_id] = self._person(row.user_id, identity, accounts, zone)
                        promises[row.user_id] = []
                    test = row.test_call_id is not None
                    promises[row.user_id].append(self._promise(promise, jobs, test=test))

        def next_run(user_id: str) -> str:
            runs = [(p["nextCheck"] or {}).get("runAt") or "9999" for p in promises[user_id]]
            return min(runs, default="9999")

        ordered = sorted(people, key=next_run)
        result = [{"user": people[uid], "promises": promises[uid]} for uid in ordered]
        log_event("admin_viewed_followups", count=sum(len(items) for items in promises.values()))
        return result

    def _person(
        self, user_id: str, identity: str, accounts: dict[str, str], zone: str | None
    ) -> dict[str, Any]:
        if is_client_identity(identity):
            email = accounts.get(identity.removeprefix("client:u_"))
            return {
                "id": user_id,
                "kind": "browser",
                "label": email or "Website account",
                "timeZone": zone,
            }
        if self._simulated and identity == self._simulated:
            return {
                "id": user_id,
                "kind": "simulated",
                "label": "Simulated caller",
                "timeZone": zone,
            }
        return {"id": user_id, "kind": "phone", "label": mask_phone(identity), "timeZone": zone}

    @staticmethod
    def _promise(promise: Promise, jobs: list[FollowupJob], *, test: bool) -> dict[str, Any]:
        mine = [job for job in jobs if job.promise_id == promise.id]
        upcoming = next((job for job in mine if job.status in _OPEN_JOBS), None)
        last = next((job for job in mine if job.status in _FINISHED_JOBS), None)
        due = None
        if promise.due_at is not None:
            due = {"at": _iso(promise.due_at), "hasTime": promise.due_has_time}
        return {
            "id": promise.id,
            "kind": promise.kind.value,
            "party": promise.party.value,
            "what": promise.what,
            "conditions": promise.conditions,
            "company": promise.company,
            "due": due,
            "reference": promise.reference if test else mask_reference(promise.reference),
            "status": promise.status.value,
            "hedged": promise.certainty.value == "hedged",
            "test": test,
            "checkable": promise.is_company_commitment and promise.is_open,
            "nextCheck": (
                {
                    "jobId": upcoming.id,
                    "runAt": _iso(upcoming.run_at),
                    "status": upcoming.status,
                    "attempt": upcoming.attempt,
                }
                if upcoming
                else None
            ),
            "lastCall": (
                {"status": last.status, "at": _iso(last.updated_at), "note": last.last_error}
                if last
                else None
            ),
        }

    async def overview(self, live_sessions: int, active_test_call: bool) -> dict[str, Any]:
        day = self._clock().replace(hour=0, minute=0, second=0, microsecond=0)
        async with self._db.session() as session:
            calls_today = await session.scalar(
                select(func.count()).select_from(CallSession).where(CallSession.created_at >= day)
            )
            scheduled = await session.scalar(
                select(func.count())
                .select_from(FollowupJob)
                .where(FollowupJob.status == JobStatus.SCHEDULED.value)
            )
            dialled_today = await session.scalar(
                select(func.count()).select_from(FollowupJob).where(FollowupJob.dialed_at >= day)
            )
            unreached = await session.scalar(
                select(func.count())
                .select_from(FollowupJob)
                .where(
                    FollowupJob.status == JobStatus.UNREACHED.value, FollowupJob.updated_at >= day
                )
            )
            tests_today = await session.scalar(
                select(func.count()).select_from(TestCall).where(TestCall.created_at >= day)
            )
        return {
            "liveSessions": live_sessions,
            "testCallLive": active_test_call,
            "callsToday": int(calls_today or 0),
            "testCallsToday": int(tests_today or 0),
            "followUpsScheduled": int(scheduled or 0),
            "followUpsDialledToday": int(dialled_today or 0),
            "unreachedToday": int(unreached or 0),
        }

    async def calls(self, limit: int) -> list[dict[str, Any]]:
        counts = (
            select(PromiseRow.session_id, func.count().label("n"))
            .group_by(PromiseRow.session_id)
            .subquery()
        )
        async with self._db.session() as session:
            rows = (
                await session.execute(
                    select(CallSession, counts.c.n)
                    .outerjoin(counts, counts.c.session_id == CallSession.id)
                    .order_by(CallSession.created_at.desc())
                    .limit(limit)
                )
            ).all()
        return [
            {
                "id": row.id,
                "kind": row.kind,
                "state": row.state,
                "test": row.test_call_id is not None,
                "announced": row.announced_at is not None,
                "promises": int(n or 0),
                "createdAt": _iso(row.created_at),
                "endedAt": _iso(row.ended_at),
                "endReason": row.end_reason,
            }
            for row, n in rows
        ]

    async def jobs(self, limit: int) -> list[dict[str, Any]]:
        async with self._db.session() as session:
            rows = await session.scalars(
                select(FollowupJob).order_by(FollowupJob.created_at.desc()).limit(limit)
            )
            return [
                {
                    "id": job.id,
                    "kind": job.kind,
                    "status": job.status,
                    "attempt": job.attempt,
                    "runAt": _iso(job.run_at),
                    "dialledAt": _iso(job.dialed_at),
                    "lastError": job.last_error,
                }
                for job in rows
            ]

    async def test_calls(self, limit: int) -> list[dict[str, Any]]:
        async with self._db.session() as session:
            rows = await session.scalars(
                select(TestCall).order_by(TestCall.created_at.desc()).limit(limit)
            )
            return [
                {
                    "id": row.id,
                    "mode": row.mode,
                    "scenario": row.scenario,
                    "twist": row.twist,
                    "status": row.status,
                    "createdAt": _iso(row.created_at),
                    "endedAt": _iso(row.ended_at),
                    "endReason": row.end_reason,
                }
                for row in rows
            ]
