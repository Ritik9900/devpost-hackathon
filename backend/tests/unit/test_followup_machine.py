"""The follow-up call (AGENTS.md 7.5) and recall in a second merged call (F15, section 4.5)."""

import dataclasses
from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain import scripts
from app.domain.conversation import EndCall, Heard, Say, SpeechFinished, Timer, TimerFired
from app.domain.followup import (
    ConfirmCallbacks,
    DisableCallbacks,
    FollowupConfig,
    FollowupMachine,
    FollowupState,
    RecordOutcome,
    RecordUserReport,
    Reschedule,
    RescheduleResult,
    WithdrawConsent,
)
from app.domain.promise import Status
from app.domain.scheduling import JobKind
from tests.conftest import WAKE
from tests.unit.test_recap import COMMITMENT, REQUIREMENT

NY = ZoneInfo("America/New_York")
FRIDAY_1PM = datetime(2027, 1, 8, 13, 0, tzinfo=NY)
CORRECTED = dataclasses.replace(
    COMMITMENT,
    reference="4792",
    success_test="Does the email say a van with a ramp was assigned?",
    expected_detail="the vehicle type",
)


def machine(*, reverse_merge: bool = False, kind: JobKind = JobKind.CHECK) -> FollowupMachine:
    m = FollowupMachine(
        FollowupConfig(
            wake_phrases=(WAKE,),
            zone=NY,
            promise=CORRECTED,
            requirement=REQUIREMENT,
            call_day="on Thursday",
            kind=kind,
            reverse_merge=reverse_merge,
            max_session_seconds=300,
        )
    )
    m.start()
    return m


def heard(m: FollowupMachine, text: str, at: datetime = FRIDAY_1PM) -> list[object]:
    return list(m.handle(Heard(text, final=True, at=at)))


def says(effects: list[object]) -> list[str]:
    return [e.text for e in effects if isinstance(e, Say)]


def finish(m: FollowupMachine, effects: list[object]) -> list[object]:
    spoken = [e for e in effects if isinstance(e, Say)]
    return list(m.handle(SpeechFinished(spoken[-1].speech_id))) if spoken else []


def at_question() -> FollowupMachine:
    m = machine()
    effects = heard(m, "Yes, it's me, go ahead")
    assert ConfirmCallbacks() in effects
    assert says(effects) == ["Does the email say a van with a ramp was assigned?"]
    return m


def test_opening_never_mentions_details() -> None:
    for line in (scripts.FOLLOWUP_OPENING, scripts.FOLLOWUP_OPENING_RETRY, scripts.VOICEMAIL):
        assert "4792" not in line and "four" not in line and "van" not in line


def test_story_partial_outcome_then_slow_facts() -> None:
    m = at_question()
    effects = heard(m, "The email came. It just says ride booked.")
    assert RecordOutcome(Status.PARTIAL) in effects
    assert RecordOutcome(Status.KEPT) not in effects
    assert says(effects) == [
        "So the vehicle type is still missing. I heard you need to reply yes, to keep the ride, "
        "by four in the afternoon on Friday the eighth of January. "
        "Would you like the details for your call?"
    ]
    facts = says(heard(m, "Yes, slowly"))[0]
    assert facts.startswith("On Thursday, I heard an email showing a van with a ramp is assigned")
    assert "four ... seven ... nine ... two" in facts
    closing = heard(m, "no thanks")
    assert says(closing) == [scripts.GOODBYE]
    assert finish(m, closing) == [EndCall("done")]


def test_kept_marks_only_the_checked_outcome() -> None:
    m = at_question()
    effects = heard(m, "Yes it does")
    assert effects.count(RecordOutcome(Status.KEPT)) == 1
    assert "Remember, i heard you need to reply yes" in says(effects)[0].replace(
        "I heard", "i heard"
    )


def test_broken_offers_the_facts() -> None:
    m = at_question()
    effects = heard(m, "No, nothing yet")
    assert RecordOutcome(Status.BROKEN) in effects
    assert m.state is FollowupState.OFFER_FACTS


def test_progress_check_never_calls_an_unexpired_promise_broken() -> None:
    m = machine(kind=JobKind.PROGRESS)
    heard(m, "yes")
    early = datetime(2027, 1, 8, 10, 0, tzinfo=NY)  # before the noon promise
    effects = heard(m, "No, nothing yet", at=early)
    assert not any(isinstance(e, RecordOutcome) for e in effects)
    assert "isn't due until noon" in says(effects)[0]


def test_not_checked_asks_when_to_call_and_never_silently_reschedules() -> None:
    m = at_question()
    effects = heard(m, "I haven't checked")
    assert says(effects) == [scripts.ASK_WHEN]
    assert not any(isinstance(e, Reschedule) for e in effects)
    effects = heard(m, "tomorrow at 9am")
    assert any(isinstance(e, Reschedule) for e in effects)
    done = list(m.handle(RescheduleResult(None, datetime(2027, 1, 9, 9, 0, tzinfo=NY))))
    assert "I'll call you back at nine in the morning on Saturday" in says(done)[0]


def test_another_date_is_recorded_as_you_told_me() -> None:
    m = at_question()
    effects = heard(m, "They said it's now coming Monday")
    reports = [e for e in effects if isinstance(e, RecordUserReport)]
    assert reports and reports[0].due_at.date() == datetime(2027, 1, 11).date()
    assert not any(isinstance(e, RecordOutcome) for e in effects)  # the original is unchanged
    assert says(effects)[0].startswith("You told me")


def test_wrong_person_gets_no_details_and_no_more_calls() -> None:
    m = machine()
    effects = heard(m, "Wrong number")
    assert DisableCallbacks() in effects
    assert says(effects) == [scripts.WRONG_PERSON]


def test_stop_calling_me_withdraws_consent_at_once() -> None:
    m = at_question()
    effects = heard(m, "Stop calling me")
    assert WithdrawConsent() in effects
    assert says(effects) == [scripts.STOP_CALLING]


def test_silence_retries_once_then_closes() -> None:
    m = machine()
    first = list(m.handle(TimerFired(Timer.ANSWER_TIMEOUT)))
    assert says(first) == [scripts.FOLLOWUP_OPENING_RETRY]
    second = list(m.handle(TimerFired(Timer.ANSWER_TIMEOUT)))
    assert says(second) == [scripts.GIVE_UP]


# ---- F15: recall in the next merged call -----------------------------------------------------


def recall_ready() -> FollowupMachine:
    m = machine(reverse_merge=True)
    heard(m, "yes")
    heard(m, "it just says ride booked")
    heard(m, "yes")  # read the facts
    effects = heard(m, f"{WAKE}, wait")
    assert says(effects) == [scripts.waiting_ack(WAKE)]
    finish(m, effects)
    assert m.state is FollowupState.WAITING
    return m


def test_nothing_from_earlier_is_read_before_a_fresh_introduction() -> None:
    m = recall_ready()
    for text in (
        "Thank you for holding",
        "What were you told?",
        f"{WAKE}, read back Thursday's promise",
    ):
        assert says(heard(m, text)) == []
    assert list(m.handle(TimerFired(Timer.ANSWER_TIMEOUT))) == []  # no reminders while waiting


def test_reads_only_the_requested_promise_after_introduction() -> None:
    m = recall_ready()
    intro = heard(m, f"{WAKE}, introduce yourself")
    assert says(intro) == [scripts.ANNOUNCEMENT]
    finish(m, intro)
    assert m.state is FollowupState.RECALL
    assert says(heard(m, "I see the booking. What were you told?")) == []
    effects = heard(m, f"{WAKE}, read back Thursday's promise")
    assert says(effects)[0].startswith("On Thursday, I heard an email showing a van")


def test_objection_in_the_second_call_leaves() -> None:
    m = recall_ready()
    effects = heard(m, "Sorry, no AI on this call")
    assert says(effects) == [scripts.FOLLOWUP_OBJECTION]


def test_without_reverse_merge_the_call_ends_after_the_private_read_back() -> None:
    m = machine(reverse_merge=False)
    heard(m, "yes")
    heard(m, "it just says ride booked")
    heard(m, "yes")
    effects = heard(m, f"{WAKE}, wait")
    assert says(effects) == [scripts.GOODBYE]
