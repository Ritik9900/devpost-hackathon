"""The follow-up worker's safety rules (AGENTS.md 7.5 worker rules, 9 retention, 10 abuse)."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.db.database import Database
from app.db.models import FollowupJob
from app.domain.conversation import SessionKind
from app.domain.limits import ConsentKind
from app.domain.promise import Status
from app.domain.scheduling import JobKind, JobStatus
from app.integrations.twilio.calls import CallError
from app.services.consent import ConsentService
from app.services.followups import CallPolicy, FollowupService
from app.services.housekeeping import Housekeeping, memory_sentence
from tests.conftest import CALLER
from tests.fakes import Clock, FakeCalls
from tests.unit import test_recap

pytestmark = pytest.mark.anyio

# The story's promises, with ids the database accepts.
COMMITMENT = replace(test_recap.COMMITMENT, id="00000000-0000-0000-0000-000000000001")
REQUIREMENT = replace(test_recap.REQUIREMENT, id="00000000-0000-0000-0000-000000000002")

NY = ZoneInfo("America/New_York")
THURSDAY = datetime(2027, 1, 7, 10, 30, tzinfo=NY)
FRIDAY_1PM = datetime(2027, 1, 8, 13, 0, tzinfo=NY)


def service(db: Database, clock: Clock, **policy: object) -> FollowupService:
    values: dict[str, object] = {
        "callbacks_enabled": True,
        "allowed_countries": frozenset({"US", "CA"}),
        "max_daily_calls": 100,
        "practice_delay": timedelta(seconds=60),
    }
    values.update(policy)
    return FollowupService(db, CallPolicy(**values), clock=clock)  # type: ignore[arg-type]


async def witnessed(
    db: Database, clock: Clock, *, consent: bool = True, with_deadline: bool = True
) -> str:
    """A finished witnessed call with the story's promises. Returns the session id.

    `with_deadline=False` leaves out the customer's 4 pm reply deadline, which would otherwise
    make a retry three hours after 1 pm too late to be useful.
    """
    db._clock = clock
    async with db.unit() as repo:
        user, _ = await repo.users.get_or_create(CALLER, timezone="America/New_York")
        session_id = await repo.sessions.create(
            user_id=user.id, call_sid="CA1", kind=SessionKind.WITNESS, state="ENDED", token_hash="x"
        )
        promises = [COMMITMENT, REQUIREMENT] if with_deadline else [COMMITMENT]
        await repo.promises.save_all(session_id=session_id, user_id=user.id, promises=promises)
        if consent:
            await repo.consents.record(
                user_id=user.id,
                kind=ConsentKind.CALLBACK,
                granted=True,
                script_version="v1",
                call_sid="CA1",
            )
    return session_id


async def job_status(db: Database, promise_id: str) -> list[tuple[JobStatus, int]]:
    async with db.session() as session:
        rows = await session.execute(
            select(FollowupJob.status, FollowupJob.attempt)
            .where(FollowupJob.promise_id == promise_id)
            .order_by(FollowupJob.attempt)
        )
        return [(JobStatus(s), a) for s, a in rows]


async def test_schedules_only_company_commitments(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    outcomes = await service(db, clock).schedule_for_session(session_id)
    assert len(outcomes) == 1 and outcomes[0].job_id
    assert outcomes[0].run_at is not None
    assert outcomes[0].run_at.astimezone(NY) == FRIDAY_1PM
    assert await job_status(db, REQUIREMENT.id) == []


async def test_no_callback_without_recorded_consent(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock, consent=False)
    (outcome,) = await service(db, clock).schedule_for_session(session_id)
    assert outcome.job_id is None and outcome.refusal == "no_consent"


async def test_kill_switch_stops_scheduling_and_dialling(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    await service(db, clock).schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)
    calls = FakeCalls()
    assert await service(db, clock, callbacks_enabled=False).run_dialer_once(calls) == 0
    assert calls.placed == []
    assert await job_status(db, COMMITMENT.id) == [(JobStatus.CANCELLED, 1)]


async def test_stop_calling_me_cancels_every_job_at_once(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    await service(db, clock).schedule_for_session(session_id)
    async with db.unit() as repo:
        user = await repo.users.find_by_phone(CALLER)
    assert user is not None
    await ConsentService(db).withdraw(user_id=user.id, call_sid="CA2", reason="stop")
    assert await job_status(db, COMMITMENT.id) == [(JobStatus.CANCELLED, 1)]


async def test_dialling_is_committed_before_twilio_and_never_repeated(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)

    seen_status: list[list[tuple[JobStatus, int]]] = []

    class Inspecting(FakeCalls):
        async def place_followup(self, *, to: str, job_id: str) -> str:
            seen_status.append(await job_status(db, COMMITMENT.id))
            return await super().place_followup(to=to, job_id=job_id)

    calls = Inspecting()
    assert await followups.run_dialer_once(calls) == 1
    assert seen_status == [[(JobStatus.DIALING, 1)]]  # committed before Twilio was called
    assert await followups.run_dialer_once(calls) == 0
    assert len(calls.placed) == 1


async def test_crash_after_dialing_finds_the_call_instead_of_redialling(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    followups = service(db, clock)
    (outcome,) = await followups.schedule_for_session(session_id)
    assert outcome.job_id
    async with db.unit() as repo:  # the worker died right after committing `dialing`
        await repo.jobs.transition(
            outcome.job_id, to=JobStatus.DIALING, from_=[JobStatus.SCHEDULED], dialed_at=clock.now
        )
    clock.advance(minutes=5)
    calls = FakeCalls(existing_call="CA_FOUND")
    await followups.run_dialer_once(calls)
    assert calls.lookups == 1
    assert calls.placed == []
    async with db.unit() as repo:
        job = await repo.jobs.get(outcome.job_id)
    assert job is not None and job.status is JobStatus.IN_PROGRESS and job.call_sid == "CA_FOUND"


async def test_crash_with_no_call_found_retries_later_not_now(db: Database) -> None:
    clock = Clock(FRIDAY_1PM)
    session_id = await witnessed(db, clock)
    followups = service(db, clock)
    async with db.unit() as repo:
        job_id = await repo.jobs.create(
            promise_id=COMMITMENT.id, kind=JobKind.CHECK, run_at=clock.now
        )
        await repo.jobs.transition(
            job_id, to=JobStatus.DIALING, from_=[JobStatus.SCHEDULED], dialed_at=clock.now
        )
    assert session_id
    clock.advance(minutes=5)
    calls = FakeCalls(existing_call=None)
    await followups.run_dialer_once(calls)
    assert calls.placed == []  # never redialled blindly
    # A retry at 4:05 pm would miss the 4 pm reply deadline, so it is not useful: unreached.
    assert await job_status(db, COMMITMENT.id) == [(JobStatus.UNREACHED, 1)]


async def test_retry_that_would_miss_the_deadline_is_not_made(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)
    calls = FakeCalls()
    await followups.run_dialer_once(calls)
    ((_, job_id),) = calls.placed
    await followups.on_call_status(job_id=job_id, call_status="no-answer", answered_by="")
    assert await job_status(db, COMMITMENT.id) == [(JobStatus.UNREACHED, 1)]
    async with db.unit() as repo:
        record = await repo.promises.get(COMMITMENT.id)
    assert record is not None and record.promise.status is Status.UNREACHED


async def confirm_number(db: Database) -> None:
    """The person answered an earlier callback and agreed to more calls."""
    async with db.unit() as repo:
        user = await repo.users.find_by_phone(CALLER)
        assert user is not None
        await repo.consents.record(
            user_id=user.id,
            kind=ConsentKind.CALLBACK_CONFIRMED,
            granted=True,
            script_version="v1",
            call_sid="CA0",
        )


async def test_unconfirmed_number_retry_waits_for_the_next_day(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock, with_deadline=False)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)
    calls = FakeCalls()
    await followups.run_dialer_once(calls)
    ((_, job_id),) = calls.placed
    await followups.on_call_status(job_id=job_id, call_status="no-answer", answered_by="")
    clock.advance(hours=3)
    assert await followups.run_dialer_once(calls) == 0  # one callback a day to this number
    async with db.unit() as repo:
        run_at = await repo.session.scalar(
            select(FollowupJob.run_at).where(FollowupJob.attempt == 2)
        )
    assert run_at is not None
    assert run_at.astimezone(NY) == datetime(2027, 1, 9, 9, 0, tzinfo=NY)


async def test_no_answer_gets_one_retry_then_unreached(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock, with_deadline=False)
    await confirm_number(db)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)
    calls = FakeCalls()
    await followups.run_dialer_once(calls)
    ((_, job_id),) = calls.placed
    await followups.on_call_status(job_id=job_id, call_status="no-answer", answered_by="")
    await followups.on_call_status(job_id=job_id, call_status="no-answer", answered_by="")  # repeat
    statuses = await job_status(db, COMMITMENT.id)
    assert statuses == [(JobStatus.FAILED, 1), (JobStatus.SCHEDULED, 2)]
    async with db.unit() as repo:
        run_at = await repo.session.scalar(
            select(FollowupJob.run_at).where(FollowupJob.attempt == 2)
        )
    assert run_at is not None and run_at - clock.now >= timedelta(hours=3)

    # The retry is not answered either: no third attempt.
    clock.now = run_at
    await followups.run_dialer_once(calls)
    retry_job = calls.placed[-1][1]
    assert retry_job != job_id
    await followups.on_call_status(job_id=retry_job, call_status="busy", answered_by="")
    assert await job_status(db, COMMITMENT.id) == [
        (JobStatus.FAILED, 1),
        (JobStatus.UNREACHED, 2),
    ]


async def test_voicemail_counts_as_not_reached(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)
    calls = FakeCalls()
    await followups.run_dialer_once(calls)
    ((_, job_id),) = calls.placed
    await followups.on_answered(job_id=job_id, call_sid="CA9", answered_by="machine_start")
    await followups.on_call_status(
        job_id=job_id, call_status="completed", answered_by="machine_start"
    )
    assert (await job_status(db, COMMITMENT.id))[0][0] is JobStatus.UNREACHED


async def test_twilio_refusal_is_recorded_and_retried(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock, with_deadline=False)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    clock.now = FRIDAY_1PM.astimezone(clock.now.tzinfo)
    assert await followups.run_dialer_once(FakeCalls(fail_with=CallError("twilio_21215"))) == 0
    statuses = await job_status(db, COMMITMENT.id)
    assert statuses == [(JobStatus.FAILED, 1), (JobStatus.SCHEDULED, 2)]


async def test_new_numbers_get_one_callback_a_day(db: Database) -> None:
    clock = Clock(FRIDAY_1PM)
    await witnessed(db, clock)
    second = replace(COMMITMENT, id="00000000-0000-0000-0000-0000000000aa", what="a refund")
    async with db.unit() as repo:
        user = await repo.users.find_by_phone(CALLER)
        assert user is not None
        record = await repo.promises.get(COMMITMENT.id)
        assert record is not None
        await repo.promises.save_all(
            session_id=record.session_id, user_id=user.id, promises=[second]
        )
        for promise in (COMMITMENT, second):
            await repo.jobs.create(promise_id=promise.id, kind=JobKind.CHECK, run_at=clock.now)
    calls = FakeCalls()
    assert await service(db, clock).run_dialer_once(calls) == 1
    # The second call waits for tomorrow instead of ringing the same unconfirmed number again.
    statuses = await job_status(db, second.id) + await job_status(db, COMMITMENT.id)
    assert (JobStatus.SCHEDULED, 1) in statuses


async def test_outside_calling_hours_the_job_waits(db: Database) -> None:
    clock = Clock(datetime(2027, 1, 8, 21, 0, tzinfo=NY))
    await witnessed(db, clock)
    async with db.unit() as repo:
        await repo.jobs.create(promise_id=COMMITMENT.id, kind=JobKind.CHECK, run_at=clock.now)
    calls = FakeCalls()
    assert await service(db, clock).run_dialer_once(calls) == 0
    assert await job_status(db, COMMITMENT.id) == [(JobStatus.SCHEDULED, 1)]


async def test_country_limits_hold(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    (outcome,) = await service(db, clock, allowed_countries=frozenset({"CA"})).schedule_for_session(
        session_id
    )
    assert outcome.refusal == "country_not_allowed"


async def test_user_report_links_a_new_promise_and_keeps_the_original(db: Database) -> None:
    clock = Clock(FRIDAY_1PM)
    session_id = await witnessed(db, clock)
    monday = datetime(2027, 1, 11, 23, 59, tzinfo=NY)
    new_id = await service(db, clock).record_user_report(
        promise_id=COMMITMENT.id, session_id=session_id, due_at=monday, has_time=False
    )
    async with db.unit() as repo:
        original = await repo.promises.get(COMMITMENT.id)
        linked = await repo.promises.get(new_id or "")
        assert original is not None and linked is not None
        assert original.promise.due_at == COMMITMENT.due_at
        assert linked.promise.replaces_id == COMMITMENT.id
        assert await repo.promises.has_event(new_id or "", "user_reported")


async def test_retention_deletes_old_practice_and_closed_promises(db: Database) -> None:
    clock = Clock(THURSDAY)
    await witnessed(db, clock)
    async with db.unit() as repo:
        await repo.promises.set_status(COMMITMENT.id, Status.KEPT)
        user = await repo.users.find_by_phone(CALLER)
        assert user is not None
        await repo.sessions.create(
            user_id=user.id,
            call_sid="CA_P",
            kind=SessionKind.PRACTICE,
            state="ENDED",
            token_hash="x",
        )
    clock.advance(days=91)
    result = await Housekeeping(db, None, clock=clock).cleanup()
    assert result.practice_sessions == 1
    assert result.closed_promises == 1


def test_memory_sentence_carries_no_sensitive_detail() -> None:
    sentence = memory_sentence(replace(COMMITMENT, company="Acme Rides", status=Status.PARTIAL))
    assert sentence == "Acme Rides promised a document; it was partly kept."
    assert "4729" not in sentence and "ramp" not in sentence


# ---- two workers on real Postgres ----------------------------------------------------------


@pytest.mark.postgres
async def test_two_workers_never_place_two_calls_for_one_job(pg_db: Database) -> None:
    clock = Clock(FRIDAY_1PM)
    await witnessed(pg_db, clock)
    async with pg_db.unit() as repo:
        for _ in range(3):
            await repo.jobs.create(promise_id=COMMITMENT.id, kind=JobKind.CHECK, run_at=clock.now)
            clock.advance(seconds=1)
    calls = FakeCalls()
    workers = [service(pg_db, clock, max_daily_calls=100) for _ in range(4)]
    await asyncio.gather(*(w.run_dialer_once(calls) for w in workers))
    job_ids = [job_id for _, job_id in calls.placed]
    assert len(job_ids) == len(set(job_ids))


# ---- follow up now -------------------------------------------------------------------------


async def test_follow_up_now_replaces_the_planned_check(db: Database) -> None:
    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    followups = service(db, clock)
    await followups.schedule_for_session(session_id)
    outcome = await followups.follow_up_now(COMMITMENT.id, asked_by_user=False)
    assert outcome.refusal is None and outcome.run_at == clock.now
    assert sorted(await job_status(db, COMMITMENT.id)) == [
        (JobStatus.CANCELLED, 1),
        (JobStatus.SCHEDULED, 1),
    ]
    calls = FakeCalls()
    assert await followups.run_dialer_once(calls) == 1  # the worker calls straight away


async def test_follow_up_now_still_respects_consent_and_hours(db: Database) -> None:
    clock = Clock(THURSDAY)
    await witnessed(db, clock, consent=False)
    followups = service(db, clock)
    assert (
        await followups.follow_up_now(COMMITMENT.id, asked_by_user=False)
    ).refusal == "no_consent"
    clock.now = datetime(2027, 1, 7, 22, 0, tzinfo=NY)
    refused = await followups.follow_up_now(COMMITMENT.id, asked_by_user=True)
    assert refused.refusal == "outside_hours"


async def test_asking_for_a_call_yourself_counts_as_consent(db: Database) -> None:
    clock = Clock(THURSDAY)
    await witnessed(db, clock, consent=False)
    outcome = await service(db, clock).follow_up_now(COMMITMENT.id, asked_by_user=True)
    assert outcome.refusal is None
    async with db.unit() as repo:
        user = await repo.users.find_by_phone(CALLER)
        assert user is not None
        assert await repo.consents.latest(user.id, ConsentKind.CALLBACK) is True
        assert await repo.consents.latest(user.id, ConsentKind.CALLBACK_CONFIRMED) is True


async def test_follow_up_now_is_refused_while_a_call_is_live_or_for_closed_promises(
    db: Database,
) -> None:
    clock = Clock(FRIDAY_1PM)
    await witnessed(db, clock)
    followups = service(db, clock)
    await followups.follow_up_now(COMMITMENT.id, asked_by_user=False)
    await followups.run_dialer_once(FakeCalls())
    assert (
        await followups.follow_up_now(COMMITMENT.id, asked_by_user=False)
    ).refusal == "already_calling"
    assert (
        await followups.follow_up_now(REQUIREMENT.id, asked_by_user=False)
    ).refusal == "not_checkable"
    async with db.unit() as repo:
        await repo.promises.set_status(COMMITMENT.id, Status.KEPT)
    assert (await followups.follow_up_now(COMMITMENT.id, asked_by_user=False)).refusal == "closed"


async def test_dashboard_follow_ups_mask_real_callers(db: Database) -> None:
    from app.services.web_views import AdminViews, mask_phone, mask_reference

    clock = Clock(THURSDAY)
    session_id = await witnessed(db, clock)
    await service(db, clock).schedule_for_session(session_id)
    (person,) = await AdminViews(db, clock=clock).followups()
    assert person["user"] == {
        "id": person["user"]["id"],
        "kind": "phone",
        "label": "+1 ••• ••• 0100",
        "timeZone": "America/New_York",
    }
    commitment = next(p for p in person["promises"] if p["kind"] == "commitment")
    assert commitment["what"].startswith("an email")
    assert commitment["reference"] == "••29"
    assert commitment["nextCheck"]["runAt"] == "2027-01-08T18:00:00+00:00"
    assert commitment["checkable"] is True
    assert mask_phone("+12125550100") == "+1 ••• ••• 0100" and mask_reference("4") == "••"
