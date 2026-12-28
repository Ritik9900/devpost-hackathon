"""The wedding-ride story end to end (AGENTS.md 1): real state machines, database and worker, with
a scripted extractor in place of the LLM and a fake Twilio."""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.db.database import Database
from app.db.models import PromiseRow
from app.domain import scripts
from app.domain.promise import Kind, Status
from app.domain.scheduling import JobStatus
from app.services.sessions import Accepted
from tests.conftest import CALLER, WAKE
from tests.fakes import CORRECTION_LINE, REP_LINE, FakeCalls
from tests.replay.harness import Call, Stack, build_stack, connect, dial_in, settle

pytestmark = pytest.mark.anyio

NY = ZoneInfo("America/New_York")
THURSDAY = datetime(2027, 1, 7, 10, 30, tzinfo=NY)


async def witnessed_call(db: Database) -> tuple[Stack, Call]:
    stack = build_stack(db, start=THURSDAY)
    call = await dial_in(stack)
    await call.say("Yes")  # consent to a callback
    assert call.take() == [f"{scripts.CONSENT_YES} {scripts.ready(WAKE)}"]
    await call.say(f"{WAKE}, introduce yourself")
    assert call.take() == [scripts.ANNOUNCEMENT]
    return stack, call


async def test_thursday_call_reads_back_and_corrects_one_field(db: Database) -> None:
    _, call = await witnessed_call(db)
    await call.say("The ride is for Saturday morning. How will I know it's the right van?")
    await call.say(REP_LINE)
    assert call.take() == []  # silent while the company speaks

    await call.say(f"{WAKE}, what did you get?", partial=True)
    (recap,) = call.take()
    assert recap.startswith(
        "I heard an email showing a van with a ramp is assigned, "
        "by noon on Friday the eighth of January. "
        "I heard you need to reply yes, to keep the ride, "
        "by four in the afternoon on Friday the eighth of January. "
        "Reference four seven two nine."
    )

    await call.say(CORRECTION_LINE)
    assert call.take() == ["Changed. The reference is four seven nine two."]

    async with db.unit() as repo:
        promises = await repo.promises.list_for_session(call.session.session_id)
    assert len(promises) == 2  # no second ride
    assert {p.reference for p in promises} == {"4792"}
    commitment = next(p for p in promises if p.kind is Kind.COMMITMENT)
    assert commitment.due_at == datetime(2027, 1, 8, 12, 0, tzinfo=NY)
    assert commitment.status is Status.READ_BACK


async def test_reference_is_encrypted_at_rest(db: Database) -> None:
    _, call = await witnessed_call(db)
    await call.say(REP_LINE)
    await settle()
    async with db.session() as session:
        rows = (await session.execute(PromiseRow.__table__.select())).mappings().all()
    assert rows
    for row in rows:
        assert row["reference_encrypted"] and "4729" not in row["reference_encrypted"]


async def test_nothing_before_the_announcement_reaches_llm_db_or_logs(
    db: Database, caplog: pytest.LogCaptureFixture
) -> None:
    stack = build_stack(db, start=THURSDAY)
    call = await dial_in(stack)
    secret = "Your account number is eight eight one two and the refund is coming"
    with caplog.at_level(logging.INFO, logger="app.events"):
        await call.say(secret)
        await call.say(f"{WAKE}, introduce yourself")
        await call.say(REP_LINE)
        await settle(0.1)
    assert stack.extractor.seen, "the line after the announcement was extracted"
    assert all("eight eight one two" not in t for t in stack.extractor.seen)
    assert "eight eight one two" not in caplog.text
    assert "van with a ramp" not in caplog.text  # transcript text is never logged
    assert CALLER not in caplog.text


async def test_full_story_with_follow_up_call(db: Database) -> None:
    stack, call = await witnessed_call(db)
    await call.say(REP_LINE)
    await call.say(f"{WAKE}, what did you get?")
    call.take()
    await call.say(CORRECTION_LINE)
    call.take()
    await call.press("9")
    assert call.take() == [scripts.LEAVE_KEPT_NOTES]
    assert call.ended() == ["command"]
    await settle(0.1)

    # A check was scheduled for one hour after the promised noon, before the 4 pm reply deadline.
    async with db.unit() as repo:
        promises = await repo.promises.list_for_session(call.session.session_id)
        commitment = next(p for p in promises if p.kind is Kind.COMMITMENT)
        requirement = next(p for p in promises if p.kind is Kind.REQUIREMENT)
        assert await repo.jobs.has_open_job(commitment.id)
        assert not await repo.jobs.has_open_job(requirement.id)  # not a task she accepted

    # Friday, 1 pm: the worker places the call.
    stack.clock.now = datetime(2027, 1, 8, 13, 0, tzinfo=NY)
    calls = FakeCalls()
    assert await stack.followups.run_dialer_once(calls) == 1
    assert await stack.followups.run_dialer_once(calls) == 0  # never twice
    ((to, job_id),) = calls.placed
    assert to == CALLER

    plan = await stack.sessions.begin_followup(
        job_id=job_id, call_sid="CA" + "0" * 31 + "1", answered_by="human"
    )
    assert isinstance(plan, Accepted)
    assert plan.greeting == scripts.FOLLOWUP_OPENING
    followup = await connect(stack, plan, "CA" + "0" * 31 + "1", relay_id="VX9")

    await followup.say("Yes, it's me, go ahead")
    assert followup.take() == ["Does the email say a van with a ramp was assigned?"]
    await followup.say("The email came. It just says ride booked.")
    (partial,) = followup.take()
    assert partial.startswith("So the van with a ramp is still missing.")
    assert "four in the afternoon on Friday the eighth of January" in partial
    await followup.say("Yes, slowly")
    (facts,) = followup.take()
    assert facts.startswith("On Thursday, I heard an email showing a van with a ramp is assigned")
    assert "four ... seven ... nine ... two" in facts

    async with db.unit() as repo:
        record = await repo.promises.get(commitment.id)
        assert record is not None
        assert record.promise.status is Status.PARTIAL  # not kept: the email lacks the detail
        assert await repo.promises.has_event(commitment.id, "outcome")

    await stack.followups.on_call_status(
        job_id=job_id, call_status="completed", answered_by="human"
    )
    async with db.unit() as repo:
        job = await repo.jobs.get(job_id)
        assert job is not None and job.status is JobStatus.DONE


async def test_objection_deletes_notes_and_pending_work(db: Database) -> None:
    _, call = await witnessed_call(db)
    await call.say(REP_LINE)
    await settle()
    await call.say("Sorry, we can't have a third party on the line")
    assert call.take() == [scripts.OBJECTION]
    assert call.ended() == ["objection"]
    await settle(0.1)
    async with db.unit() as repo:
        assert await repo.promises.list_for_session(call.session.session_id) == []
        user = await repo.users.find_by_phone(CALLER)
        assert user is not None
        assert await repo.promises.ids_for_user(user.id) == []


async def test_practice_mode_alone_with_real_callback(db: Database) -> None:
    stack = build_stack(db, start=THURSDAY)
    call = await dial_in(stack)
    await call.press("2")
    lines = call.take()
    assert lines[:3] == [
        scripts.PRACTICE_INTRO,
        scripts.PRACTICE_REP_LINES,
        scripts.practice_prompt_wake(WAKE),
    ]
    assert {"type": "config", "language": {"code": "en-US", "voice": "rep-voice"}} in call.sent

    await call.say(f"{WAKE}, what did you get?")
    (recap,) = call.take()
    assert "Reference four seven two nine." in recap
    assert scripts.PRACTICE_CORRECTION_HINT in recap
    await call.say("the reference is four seven nine two")
    (changed,) = call.take()
    assert changed.startswith("Changed. The reference is four seven nine two.")
    assert scripts.PRACTICE_CALLBACK_QUESTION in changed
    await call.say("yes")
    await settle(0.1)
    assert call.take() == [scripts.PRACTICE_SCHEDULED]
    assert call.ended() == ["practice_done"]

    # About a minute later the worker calls back.
    stack.clock.advance(seconds=61)
    calls = FakeCalls()
    assert await stack.followups.run_dialer_once(calls) == 1


async def test_practice_callback_is_refused_at_night(db: Database) -> None:
    stack = build_stack(db, start=datetime(2027, 1, 7, 21, 30, tzinfo=NY))
    call = await dial_in(stack)
    await call.press("2")
    call.take()
    await call.say(f"{WAKE}, what did you get?")
    await call.say("the reference is four seven nine two")
    call.take()
    await call.say("yes")
    await settle(0.1)
    (line,) = call.take()
    assert "nine in the morning and eight in the evening" in line
