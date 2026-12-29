"""Follow-up calls: scheduling, dialling and call status (AGENTS.md 7.5 and 8.4).

Worker rules:
1. Due jobs are claimed with SELECT ... FOR UPDATE SKIP LOCKED.
2. Consent, calling hours, attempts and daily limits are checked again just before dialling.
3. A job is set to `dialing` and committed before Twilio is called, because creating a call is not
   idempotent.
4. A job found in `dialing` after a crash is matched against Twilio's call list, never redialled
   blindly.
5. At most one retry, at least three hours later, only while still useful; then `unreached`.
6. Every dial counts toward the daily caps.
7. Duplicate or out-of-order status callbacks change nothing: jobs only move forward.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Protocol

from app.db.database import Database
from app.db.repositories import JobRecord, PromiseRecord, Repositories, UserRecord
from app.domain.conversation import SessionKind
from app.domain.limits import (
    MAX_ATTEMPTS,
    CallFacts,
    ConsentKind,
    Refusal,
    may_call,
)
from app.domain.phones import country_of, is_client_identity
from app.domain.promise import Kind, Promise, Status
from app.domain.scheduling import (
    ACTIVE_JOB_STATUSES,
    RETRY_USEFUL_FOR,
    JobKind,
    JobStatus,
    NoPlan,
    in_call_window,
    next_window,
    plan_check,
    plan_practice,
    plan_retry,
    zone_of,
)
from app.integrations.twilio.calls import CallError
from app.observability.log import log_event
from app.services.clock import WallClock, utc_now

STALE_DIALING_AFTER = timedelta(minutes=2)
CLAIM_BATCH = 5
_UNANSWERED_STATUSES = frozenset({"busy", "no-answer", "failed", "canceled"})
_PRACTICE_USEFUL_FOR = timedelta(minutes=10)


class CallPlacer(Protocol):
    async def place_followup(self, *, to: str, job_id: str) -> str: ...

    async def find_call(self, *, to: str, since: datetime) -> str | None: ...


@dataclass(frozen=True, slots=True)
class CallPolicy:
    callbacks_enabled: bool
    allowed_countries: frozenset[str]
    max_daily_calls: int
    practice_delay: timedelta


@dataclass(frozen=True, slots=True)
class ScheduleOutcome:
    job_id: str | None
    refusal: str | None
    run_at: datetime | None = None


def customer_cutoff(promises: Sequence[Promise], now: datetime) -> datetime | None:
    """The earliest customer deadline from the call that is still ahead."""
    deadlines = [
        p.due_at
        for p in promises
        if p.kind is Kind.REQUIREMENT and p.is_open and p.due_at is not None and p.due_at > now
    ]
    return min(deadlines, default=None)


class FollowupService:
    def __init__(self, db: Database, policy: CallPolicy, *, clock: WallClock = utc_now) -> None:
        self._db = db
        self._policy = policy
        self._clock = clock

    # ---- checks ------------------------------------------------------------------------------

    async def _facts(
        self,
        repo: Repositories,
        *,
        user: UserRecord,
        phone: str,
        zone: tzinfo | None,
        at: datetime,
        attempt: int,
        count_calls: bool,
        practice: bool = False,
    ) -> CallFacts:
        consent_kind = ConsentKind.PRACTICE_CALLBACK if practice else ConsentKind.CALLBACK
        consent = await repo.consents.latest(user.id, consent_kind) is True
        confirmed = await repo.consents.latest(user.id, ConsentKind.CALLBACK_CONFIRMED) is True
        calls_today = calls_to_number = 0
        if count_calls:
            now = self._clock()
            utc_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
            calls_today = await repo.jobs.count_dialed_since(utc_day)
            local_day = (
                now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
                if zone is not None
                else now - timedelta(days=1)
            )
            calls_to_number = await repo.jobs.count_dialed_since(local_day, user_id=user.id)
        return CallFacts(
            callbacks_enabled=self._policy.callbacks_enabled,
            consent=consent,
            # A browser is reached over the internet, so country limits do not apply.
            country_allowed=is_client_identity(phone)
            or country_of(phone) in self._policy.allowed_countries,
            has_time_zone=zone is not None,
            within_hours=zone is not None and in_call_window(at.astimezone(zone)),
            attempt=attempt,
            calls_today=calls_today,
            max_daily_calls=self._policy.max_daily_calls,
            confirmed=confirmed,
            calls_today_to_number=calls_to_number,
        )

    # ---- scheduling --------------------------------------------------------------------------

    async def schedule_for_session(self, session_id: str) -> list[ScheduleOutcome]:
        """After a witnessed call ends: one check per open company commitment with a date."""
        now = self._clock()
        outcomes: list[ScheduleOutcome] = []
        async with self._db.unit() as repo:
            record = await repo.sessions.get(session_id)
            if record is None or record.kind is not SessionKind.WITNESS:
                return []
            user = await repo.users.get(record.user_id)
            if user is None:
                return []
            phone = await repo.users.phone(user.id)
            zone = zone_of(user.timezone)
            promises = await repo.promises.list_for_session(session_id)
            cutoff = customer_cutoff(promises, now)
            for promise in promises:
                if not (promise.is_company_commitment and promise.is_open and promise.due_at):
                    continue
                if await repo.jobs.has_open_job(promise.id):
                    continue
                outcome = await self._schedule_check(repo, user, phone, zone, promise, cutoff, now)
                outcomes.append(outcome)
        for outcome in outcomes:
            log_event(
                "followup_scheduled" if outcome.job_id else "followup_not_scheduled",
                session_id=session_id,
                job_id=outcome.job_id,
                refusal=outcome.refusal,
            )
        return outcomes

    async def _schedule_check(
        self,
        repo: Repositories,
        user: UserRecord,
        phone: str,
        zone: tzinfo | None,
        promise: Promise,
        cutoff: datetime | None,
        now: datetime,
    ) -> ScheduleOutcome:
        if zone is None:
            return ScheduleOutcome(None, Refusal.NO_TIME_ZONE)
        plan = plan_check(
            due_at=promise.due_at,
            due_has_time=promise.due_has_time,
            cutoff=cutoff,
            now=now,
            zone=zone,
        )
        if plan.run_at is None:
            return ScheduleOutcome(None, plan.reason)
        facts = await self._facts(
            repo, user=user, phone=phone, zone=zone, at=plan.run_at, attempt=1, count_calls=False
        )
        refusal = may_call(facts)
        if refusal is not None:
            return ScheduleOutcome(None, refusal)
        job_id = await repo.jobs.create(promise_id=promise.id, kind=plan.kind, run_at=plan.run_at)
        await repo.promises.set_status(promise.id, Status.DUE)
        return ScheduleOutcome(job_id, None, plan.run_at)

    async def schedule_test(self, session_id: str) -> ScheduleOutcome:
        """After a website test call: check the promise in about a minute, not on its due date.

        The witness asked the usual consent question on the call, and every limit still applies.
        """
        now = self._clock()
        async with self._db.unit() as repo:
            record = await repo.sessions.get(session_id)
            user = await repo.users.get(record.user_id) if record else None
            if record is None or user is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            promises = await repo.promises.list_for_session(session_id)
            promise = next(
                (p for p in promises if p.is_company_commitment and p.is_open and p.due_at), None
            )
            if promise is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            phone = await repo.users.phone(user.id)
            zone = zone_of(user.timezone)
            run_at = now + self._policy.practice_delay
            facts = await self._facts(
                repo, user=user, phone=phone, zone=zone, at=run_at, attempt=1, count_calls=True
            )
            refusal = may_call(facts)
            if refusal is not None:
                return ScheduleOutcome(None, refusal)
            job_id = await repo.jobs.create(
                promise_id=promise.id, kind=JobKind.CHECK, run_at=run_at
            )
            await repo.promises.set_status(promise.id, Status.DUE)
        log_event("followup_scheduled", session_id=session_id, job_id=job_id, kind="test")
        return ScheduleOutcome(job_id, None, run_at)

    async def follow_up_now(self, promise_id: str, *, asked_by_user: bool) -> ScheduleOutcome:
        """Check this promise now instead of at its planned time.

        The worker places the call on its next pass, within seconds. Every limit still applies:
        consent, calling hours, caps and the kill switch. When the person asks for the call
        themselves, that request is recorded as their consent to it (and to more calls).
        """
        now = self._clock()
        async with self._db.unit() as repo:
            record = await repo.promises.get(promise_id)
            if record is None:
                return ScheduleOutcome(None, "not_found")
            if not record.promise.is_open:
                return ScheduleOutcome(None, "closed")
            if not record.promise.is_company_commitment:
                return ScheduleOutcome(None, "not_checkable")
            if await self._calling_now(repo, promise_id):
                return ScheduleOutcome(None, "already_calling")
            user = await repo.users.get(record.user_id)
            if user is None:
                return ScheduleOutcome(None, "not_found")
            if asked_by_user:
                for kind in (ConsentKind.CALLBACK, ConsentKind.CALLBACK_CONFIRMED):
                    await repo.consents.record(
                        user_id=user.id,
                        kind=kind,
                        granted=True,
                        script_version="web:call-me-now",
                        call_sid=None,
                    )
            phone = await repo.users.phone(user.id)
            zone = zone_of(user.timezone)
            facts = await self._facts(
                repo, user=user, phone=phone, zone=zone, at=now, attempt=1, count_calls=True
            )
            refusal = may_call(facts)
            if refusal is not None:
                return ScheduleOutcome(None, refusal)
            await repo.jobs.cancel_scheduled([promise_id])
            job_id = await repo.jobs.create(promise_id=promise_id, kind=JobKind.CHECK, run_at=now)
            await repo.promises.set_status(promise_id, Status.DUE)
            await repo.promises.add_event(
                promise_id, "follow_up_now", {"by": "user" if asked_by_user else "admin"}
            )
        log_event("followup_now", job_id=job_id, kind="user" if asked_by_user else "admin")
        return ScheduleOutcome(job_id, None, now)

    async def cancel(self, promise_id: str) -> int:
        """Cancel the scheduled checks of one promise."""
        async with self._db.unit() as repo:
            return await repo.jobs.cancel_scheduled([promise_id])

    @staticmethod
    async def _calling_now(repo: Repositories, promise_id: str) -> bool:
        return await repo.jobs.has_active_job(promise_id)

    async def schedule_practice(self, session_id: str) -> ScheduleOutcome:
        """Practice mode: the callback comes in about a minute, within the same limits."""
        now = self._clock()
        async with self._db.unit() as repo:
            record = await repo.sessions.get(session_id)
            if record is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            user = await repo.users.get(record.user_id)
            if user is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            promises = await repo.promises.list_for_session(session_id)
            promise = next((p for p in promises if p.is_company_commitment and p.is_open), None)
            if promise is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            phone = await repo.users.phone(user.id)
            zone = zone_of(user.timezone)
            if zone is None:
                return ScheduleOutcome(None, Refusal.NO_TIME_ZONE)
            plan = plan_practice(now=now, delay=self._policy.practice_delay, zone=zone)
            if plan.run_at is None:
                return ScheduleOutcome(None, plan.reason)
            facts = await self._facts(
                repo,
                user=user,
                phone=phone,
                zone=zone,
                at=plan.run_at,
                attempt=1,
                count_calls=True,
                practice=True,
            )
            refusal = may_call(facts)
            if refusal is not None:
                return ScheduleOutcome(None, refusal)
            job_id = await repo.jobs.create(
                promise_id=promise.id, kind=JobKind.PRACTICE, run_at=plan.run_at
            )
            await repo.promises.set_status(promise.id, Status.DUE)
        log_event("followup_scheduled", session_id=session_id, job_id=job_id, kind="practice")
        return ScheduleOutcome(job_id, None, plan.run_at)

    async def reschedule(self, *, promise_id: str, at: datetime) -> ScheduleOutcome:
        """The user said when to call back. Refused rather than moved if limits forbid that time."""
        now = self._clock()
        async with self._db.unit() as repo:
            record = await repo.promises.get(promise_id)
            if record is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            user = await repo.users.get(record.user_id)
            if user is None:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            phone = await repo.users.phone(user.id)
            zone = zone_of(user.timezone)
            if at <= now:
                return ScheduleOutcome(None, NoPlan.NO_DATE)
            facts = await self._facts(
                repo, user=user, phone=phone, zone=zone, at=at, attempt=1, count_calls=False
            )
            refusal = may_call(facts)
            if refusal is not None:
                return ScheduleOutcome(None, refusal)
            job_id = await repo.jobs.create(promise_id=promise_id, kind=JobKind.CHECK, run_at=at)
            await repo.promises.set_status(promise_id, Status.DUE)
        return ScheduleOutcome(job_id, None, at.astimezone(UTC))

    # ---- results from the follow-up call ------------------------------------------------------

    async def record_outcome(self, *, promise_id: str, status: Status) -> None:
        """Marks only the outcome being checked: an email arriving is not the ride happening."""
        async with self._db.unit() as repo:
            await repo.promises.set_status(promise_id, status)
            await repo.promises.add_event(promise_id, "outcome", {"status": status.value})
        log_event("outcome", outcome=status.value)

    async def record_user_report(
        self, *, promise_id: str, session_id: str, due_at: datetime, has_time: bool
    ) -> str | None:
        """A "you told me" date: a new linked promise. The original is never rewritten."""
        async with self._db.unit() as repo:
            original = await repo.promises.get(promise_id)
            if original is None:
                return None
            new_id = await repo.promises.create_linked(
                original, session_id=session_id, due_at=due_at, has_time=has_time
            )
            await repo.promises.add_event(new_id, "user_reported", {"source": "user_reported"})
            await repo.promises.add_event(promise_id, "new_date_reported", {"linked": new_id})
        return new_id

    # ---- call status -------------------------------------------------------------------------

    async def on_answered(
        self, *, job_id: str, call_sid: str, answered_by: str
    ) -> JobRecord | None:
        """The follow-up webhook: the call was answered by a person, machine or fax."""
        note = None
        if answered_by.startswith("machine"):
            note = "voicemail"
        elif answered_by == "fax":
            note = "fax"
        async with self._db.unit() as repo:
            job = await repo.jobs.get(job_id)
            if job is None or job.status not in ACTIVE_JOB_STATUSES:
                return None
            await repo.jobs.transition(
                job_id,
                to=JobStatus.IN_PROGRESS,
                from_=list(ACTIVE_JOB_STATUSES),
                call_sid=call_sid,
                last_error=note,
            )
            return await repo.jobs.get(job_id)

    async def on_call_status(self, *, job_id: str, call_status: str, answered_by: str) -> None:
        now = self._clock()
        async with self._db.unit() as repo:
            job = await repo.jobs.get(job_id)
            if job is None or job.status not in ACTIVE_JOB_STATUSES:
                return  # unknown, duplicate or late: jobs only move forward
            if call_status == "in-progress":
                await repo.jobs.transition(
                    job_id, to=JobStatus.IN_PROGRESS, from_=[JobStatus.DIALING]
                )
                return
            machine = answered_by.startswith("machine") or answered_by == "fax"
            unanswered = call_status in _UNANSWERED_STATUSES or (
                call_status == "completed" and (machine or job.last_error in ("voicemail", "fax"))
            )
            if call_status == "completed" and not unanswered:
                await repo.jobs.transition(
                    job_id, to=JobStatus.DONE, from_=list(ACTIVE_JOB_STATUSES)
                )
                log_event("job_done", job_id=job_id)
                return
            if not unanswered:
                return
            moved = await repo.jobs.transition(
                job_id,
                to=JobStatus.FAILED,
                from_=list(ACTIVE_JOB_STATUSES),
                last_error=job.last_error or call_status,
            )
            if moved:
                await self._retry_or_give_up(repo, job, now)

    async def _retry_or_give_up(self, repo: Repositories, job: JobRecord, now: datetime) -> None:
        record = await repo.promises.get(job.promise_id)
        if record is None:
            return
        user = await repo.users.get(record.user_id)
        zone = zone_of(user.timezone) if user else None
        if job.kind is not JobKind.PRACTICE and job.attempt < MAX_ATTEMPTS and zone is not None:
            siblings = await repo.promises.list_for_session(record.session_id)
            retry_at = plan_retry(
                first_run_at=job.run_at, now=now, cutoff=customer_cutoff(siblings, now), zone=zone
            )
            if retry_at is not None:
                await repo.jobs.create(
                    promise_id=job.promise_id,
                    kind=job.kind,
                    run_at=retry_at,
                    attempt=job.attempt + 1,
                )
                log_event("job_retry", job_id=job.id, attempt=job.attempt + 1)
                return
        await repo.jobs.transition(job.id, to=JobStatus.UNREACHED, from_=[JobStatus.FAILED])
        if record.promise.status is Status.DUE:
            await repo.promises.set_status(job.promise_id, Status.UNREACHED)
        log_event("job_unreached", job_id=job.id, attempt=job.attempt)

    # ---- the worker's dialler ----------------------------------------------------------------

    async def run_dialer_once(self, placer: CallPlacer) -> int:
        """One pass: recover crashed dials, then claim and place due calls. Returns calls placed."""
        await self._recover_stale(placer)
        now = self._clock()
        to_dial: list[tuple[JobRecord, str]] = []
        async with self._db.unit() as repo:
            for job in await repo.jobs.claim_due(now, limit=CLAIM_BATCH):
                phone = await self._decide(repo, job, now)
                if phone is not None:
                    to_dial.append((job, phone))
        # Committed: every job in to_dial is now `dialing`, so a crash cannot dial it twice.
        placed = 0
        for job, phone in to_dial:
            try:
                call_sid = await placer.place_followup(to=phone, job_id=job.id)
            except CallError as error:
                await self._dial_failed(job, str(error))
                continue
            async with self._db.unit() as repo:
                await repo.jobs.transition(
                    job.id, to=JobStatus.IN_PROGRESS, from_=[JobStatus.DIALING], call_sid=call_sid
                )
            placed += 1
            log_event("job_dialed", job_id=job.id, call_sid=call_sid, attempt=job.attempt)
        return placed

    async def _decide(self, repo: Repositories, job: JobRecord, now: datetime) -> str | None:
        """Check every limit again. Returns the number to dial, or None after rescheduling."""
        record = await repo.promises.get(job.promise_id)
        user = await repo.users.get(record.user_id) if record else None
        if record is None or user is None or not record.promise.is_open:
            await self._cancel(repo, job, "closed")
            return None
        phone = await repo.users.phone(user.id)
        zone = zone_of(user.timezone)
        facts = await self._facts(
            repo,
            user=user,
            phone=phone,
            zone=zone,
            at=now,
            attempt=job.attempt,
            count_calls=True,
            practice=job.kind is JobKind.PRACTICE,
        )
        refusal = may_call(facts)
        if refusal is None:
            # Only the worker whose update applies may dial: the claim lock is the first guard,
            # this conditional update the second.
            moved = await repo.jobs.transition(
                job.id, to=JobStatus.DIALING, from_=[JobStatus.SCHEDULED], dialed_at=now
            )
            return phone if moved else None
        waitable = (Refusal.OUTSIDE_HOURS, Refusal.DAILY_CAP, Refusal.NUMBER_DAILY_CAP)
        if refusal in waitable and zone is not None:
            later = next_window(now.astimezone(zone))
            if refusal is not Refusal.OUTSIDE_HOURS:
                tomorrow = (now + timedelta(days=1)).astimezone(zone)
                later = tomorrow.replace(hour=9, minute=0, second=0, microsecond=0)
            if later < await self._useful_until(repo, job, record, now):
                await repo.jobs.transition(
                    job.id,
                    to=JobStatus.SCHEDULED,
                    from_=[JobStatus.SCHEDULED],
                    run_at=later.astimezone(UTC),
                )
                log_event("job_deferred", job_id=job.id, refusal=refusal.value)
                return None
        await self._cancel(repo, job, refusal.value)
        return None

    async def _useful_until(
        self, repo: Repositories, job: JobRecord, record: PromiseRecord, now: datetime
    ) -> datetime:
        if job.kind is JobKind.PRACTICE:
            return job.run_at + _PRACTICE_USEFUL_FOR
        if job.kind is JobKind.PROGRESS:
            siblings = await repo.promises.list_for_session(record.session_id)
            cutoff = customer_cutoff(siblings, now)
            if cutoff is not None:
                return cutoff
        return job.run_at + RETRY_USEFUL_FOR

    async def _cancel(self, repo: Repositories, job: JobRecord, reason: str) -> None:
        await repo.jobs.transition(
            job.id, to=JobStatus.CANCELLED, from_=[JobStatus.SCHEDULED], last_error=reason
        )
        log_event("job_cancelled", job_id=job.id, refusal=reason)

    async def _dial_failed(self, job: JobRecord, error: str) -> None:
        now = self._clock()
        async with self._db.unit() as repo:
            moved = await repo.jobs.transition(
                job.id, to=JobStatus.FAILED, from_=[JobStatus.DIALING], last_error=error
            )
            if moved:
                await self._retry_or_give_up(repo, job, now)
        log_event("job_dial_failed", job_id=job.id, error=error)

    async def _recover_stale(self, placer: CallPlacer) -> None:
        """A crash after `dialing` was committed: ask Twilio whether the call exists."""
        now = self._clock()
        async with self._db.unit() as repo:
            stale = await repo.jobs.stale_dialing(older_than=now - STALE_DIALING_AFTER, limit=20)
            targets = []
            for job in stale:
                record = await repo.promises.get(job.promise_id)
                if record is not None:
                    targets.append((job, await repo.users.phone(record.user_id)))
        for job, phone in targets:
            since = (job.dialed_at or job.created_at) - timedelta(minutes=1)
            try:
                call_sid = await placer.find_call(to=phone, since=since)
            except CallError as error:
                log_event("job_recovery_failed", job_id=job.id, error=str(error))
                continue  # try again next pass; never dial without knowing
            async with self._db.unit() as repo:
                if call_sid is not None:
                    await repo.jobs.transition(
                        job.id,
                        to=JobStatus.IN_PROGRESS,
                        from_=[JobStatus.DIALING],
                        call_sid=call_sid,
                    )
                    log_event("job_recovered", job_id=job.id, call_sid=call_sid)
                    continue
                moved = await repo.jobs.transition(
                    job.id, to=JobStatus.FAILED, from_=[JobStatus.DIALING], last_error="no_call"
                )
                if moved:
                    await self._retry_or_give_up(repo, job, now)
            log_event("job_recovered", job_id=job.id, status="no_call")
