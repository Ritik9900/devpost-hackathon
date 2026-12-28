"""The witnessed-call state machine (AGENTS.md 4.1 and the product rules in section 2)."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.domain import scripts
from app.domain.conversation import (
    CancelAllTimers,
    EndCall,
    Heard,
    Interrupted,
    KeyPressed,
    Say,
    SpeechFinished,
    StartTimer,
    SwitchVoice,
    Timer,
    TimerFired,
)
from app.domain.promise import Field, FieldChanged
from app.domain.session import (
    AddToTranscript,
    DeleteNotes,
    MarkAnnounced,
    MarkReadBack,
    NotesUpdated,
    ObjectionDetected,
    PracticeCallbackResult,
    RecordConsent,
    RequestExtraction,
    SchedulePracticeCallback,
    SessionConfig,
    SessionMachine,
    SetTimeZone,
    State,
)
from tests.conftest import WAKE
from tests.unit.test_recap import COMMITMENT, REQUIREMENT

NY = ZoneInfo("America/New_York")
AT = datetime(2027, 1, 7, 15, 30, tzinfo=UTC)


def machine(*, known: bool = True, needs_zone: bool = False) -> SessionMachine:
    m = SessionMachine(
        SessionConfig(
            wake_phrases=(WAKE, "hey mary gold"),
            zone=NY,
            known_caller=known,
            needs_time_zone=needs_zone,
            max_session_seconds=1200,
        )
    )
    m.start()
    return m


def heard(m: SessionMachine, text: str, *, final: bool = True) -> list[object]:
    return list(m.handle(Heard(text, final=final, at=AT)))


def says(effects: list[object]) -> list[str]:
    return [e.text for e in effects if isinstance(e, Say)]


def finish(m: SessionMachine, effects: list[object]) -> list[object]:
    """Let the last line spoken finish playing."""
    spoken = [e for e in effects if isinstance(e, Say)]
    return list(m.handle(SpeechFinished(spoken[-1].speech_id))) if spoken else []


def listening() -> SessionMachine:
    m = machine()
    effects = heard(m, f"{WAKE}, introduce yourself")
    assert says(effects) == [scripts.ANNOUNCEMENT]
    assert MarkAnnounced() in finish(m, effects)
    assert m.state is State.LISTENING
    return m


# ---- greeting and consent ------------------------------------------------------------------


def test_known_caller_waits_for_merge_with_one_reminder() -> None:
    m = machine(known=True)
    assert m.state is State.WAITING_FOR_MERGE
    first = list(m.handle(TimerFired(Timer.MERGE_REMINDER)))
    assert says(first) == [scripts.merge_reminder(WAKE)]
    assert list(m.handle(TimerFired(Timer.MERGE_REMINDER))) == []


def test_new_caller_consent_yes_records_and_moves_on() -> None:
    m = machine(known=False)
    assert m.state is State.CONSENT
    effects = heard(m, "Yes")
    assert RecordConsent(True) in effects
    assert m.state is State.WAITING_FOR_MERGE


def test_new_caller_consent_no() -> None:
    m = machine(known=False)
    effects = heard(m, "no thanks")
    assert RecordConsent(False) in effects
    assert scripts.CONSENT_NO in says(effects)[0]


def test_unclear_consent_asks_once_then_records_nothing() -> None:
    m = machine(known=False)
    assert says(heard(m, "hmm")) == [scripts.CONSENT_REPEAT]
    effects = heard(m, "what")
    assert not any(isinstance(e, RecordConsent) for e in effects)
    assert m.state is State.WAITING_FOR_MERGE


def test_time_zone_is_asked_when_the_number_spans_several() -> None:
    m = machine(known=False, needs_zone=True)
    effects = heard(m, "yes")
    assert scripts.ASK_TIME_ZONE in says(effects)[0]
    effects = heard(m, "Pacific")
    assert SetTimeZone("America/Los_Angeles") in effects


# ---- announce first ------------------------------------------------------------------------


def test_nothing_said_before_the_announcement_is_captured() -> None:
    m = machine()
    for text in ("We'll refund forty dollars by Friday", "Your reference is 8812"):
        effects = heard(m, text)
        assert not any(isinstance(e, AddToTranscript | RequestExtraction) for e in effects)
    effects = heard(m, f"{WAKE} introduce yourself")
    # During the announcement, speech is still not captured.
    assert not any(isinstance(e, AddToTranscript) for e in heard(m, "We'll refund you"))
    finish(m, effects)
    captured = heard(m, "We'll refund forty dollars by Friday")
    assert AddToTranscript("We'll refund forty dollars by Friday", 1) in captured


def test_only_start_counts_before_the_announcement() -> None:
    m = machine()
    assert says(heard(m, f"{WAKE} what did you get")) == []
    assert m.state is State.WAITING_FOR_MERGE


def test_keypad_starts_practises_and_leaves() -> None:
    m = machine()
    assert says(list(m.handle(KeyPressed("1")))) == [scripts.ANNOUNCEMENT]
    m = machine()
    effects = list(m.handle(KeyPressed("2")))
    assert says(effects) == [scripts.PRACTICE_INTRO]
    m = machine()
    assert says(list(m.handle(KeyPressed("9")))) == [scripts.LEAVE]


def test_interrupted_announcement_plays_again_in_full() -> None:
    m = machine()
    heard(m, f"{WAKE} introduce yourself")
    assert says(list(m.handle(Interrupted()))) == [scripts.ANNOUNCEMENT]
    assert m.state is State.ANNOUNCING


def test_announcement_plays_once() -> None:
    m = listening()
    assert says(heard(m, f"{WAKE} introduce yourself")) == []
    assert says(list(m.handle(KeyPressed("1")))) == []


# ---- silent by default ---------------------------------------------------------------------


def test_silent_in_listening_without_wake_phrase() -> None:
    m = listening()
    for text in (
        "You'll get forty dollars back by Friday",
        "Is there anything else?",
        "Hey man, gold card",
        "Can I get a reference number",
    ):
        assert says(heard(m, text, final=False)) == []
        assert says(heard(m, text)) == []
    assert says(list(m.handle(TimerFired(Timer.MERGE_REMINDER)))) == []


def test_wake_phrase_in_ten_partials_causes_one_recap() -> None:
    m = listening()
    spoken: list[str] = []
    for _ in range(10):
        spoken += says(heard(m, f"{WAKE} what did you get", final=False))
    spoken += says(heard(m, f"{WAKE} what did you get"))
    assert spoken == [scripts.NOTHING_FOUND]


def test_bare_wake_phrase_recaps_after_a_short_wait() -> None:
    m = listening()
    effects = heard(m, WAKE, final=False)
    assert StartTimer(Timer.COMMAND_WAIT, 0.7) in effects
    assert says(effects) == []
    assert says(list(m.handle(TimerFired(Timer.COMMAND_WAIT)))) == [scripts.NOTHING_FOUND]


def test_words_before_the_wake_phrase_are_kept_but_the_command_is_not() -> None:
    m = listening()
    effects = heard(m, f"the refund is forty dollars, {WAKE} what did you get")
    assert AddToTranscript("the refund is forty dollars", 1) in effects


def test_wake_works_again_in_a_new_turn() -> None:
    m = listening()
    first = heard(m, f"{WAKE} recap")
    finish(m, first)
    m.handle(TimerFired(Timer.REPLY_WINDOW))
    heard(m, "thanks")  # captured, so the next recap first waits for extraction
    assert says(heard(m, f"{WAKE} recap")) == [scripts.ONE_MOMENT]


# ---- recap and corrections -----------------------------------------------------------------


def notes(
    m: SessionMachine, *promises: object, seq: int, changes: tuple[object, ...] = ()
) -> list[object]:
    return list(m.handle(NotesUpdated(tuple(promises), changes, seq)))  # type: ignore[arg-type]


def test_recap_waits_for_running_extraction_then_reads() -> None:
    m = listening()
    heard(m, "We'll email you by noon tomorrow")  # seq 1, not yet extracted
    effects = heard(m, f"{WAKE} what did you get")
    assert says(effects) == [scripts.ONE_MOMENT]
    assert RequestExtraction(urgent=True) in effects
    effects = notes(m, COMMITMENT, REQUIREMENT, seq=1)
    assert says(effects)[0].startswith("I heard an email showing a van")


def test_recap_falls_back_when_extraction_is_slow() -> None:
    m = listening()
    m.handle(NotesUpdated((COMMITMENT,), (), 0))
    heard(m, "something new")
    heard(m, f"{WAKE} recap")
    effects = list(m.handle(TimerFired(Timer.RECAP_WAIT)))
    assert says(effects)[0].startswith("I heard an email")


def test_recap_marks_read_back_after_it_plays() -> None:
    m = listening()
    notes(m, COMMITMENT, REQUIREMENT, seq=0)
    effects = heard(m, f"{WAKE} what did you get")
    after = finish(m, effects)
    assert MarkReadBack(("p1", "p2")) in after
    assert m.state is State.AWAITING_REPLY


def test_correction_in_reply_window_reads_only_the_change() -> None:
    m = listening()
    notes(m, COMMITMENT, REQUIREMENT, seq=0)
    finish(m, heard(m, f"{WAKE} what did you get"))
    effects = heard(m, "Sorry, it's four seven nine two")  # no wake phrase needed
    assert RequestExtraction(urgent=True) in effects
    import dataclasses

    corrected = dataclasses.replace(COMMITMENT, reference="4792")
    change = FieldChanged("p1", Field.REFERENCE, was_empty=False)
    effects = notes(m, corrected, REQUIREMENT, seq=1, changes=(change,))
    assert says(effects) == ["Changed. The reference is four seven nine two."]


def test_yes_in_reply_window_returns_to_listening() -> None:
    m = listening()
    notes(m, COMMITMENT, seq=0)
    finish(m, heard(m, f"{WAKE} recap"))
    heard(m, "yes, that's right")
    assert m.state is State.LISTENING


def test_reply_window_closes_after_twelve_seconds() -> None:
    m = listening()
    notes(m, COMMITMENT, seq=0)
    effects = finish(m, heard(m, f"{WAKE} recap"))
    assert StartTimer(Timer.REPLY_WINDOW, 12.0) in effects
    m.handle(TimerFired(Timer.REPLY_WINDOW))
    assert m.state is State.LISTENING


def test_keypress_stops_a_recap() -> None:
    m = listening()
    notes(m, COMMITMENT, seq=0)
    heard(m, f"{WAKE} recap")
    m.handle(Interrupted())
    assert m.state is State.LISTENING


def test_sensitive_turns_are_dropped_with_the_next_turn() -> None:
    m = listening()
    assert not any(isinstance(e, AddToTranscript) for e in heard(m, "What's your card number?"))
    assert not any(isinstance(e, AddToTranscript) for e in heard(m, "four one one one ..."))
    assert any(isinstance(e, AddToTranscript) for e in heard(m, "We'll refund you by Friday"))


# The standard Visa test number (Luhn-valid), built from parts.
TEST_CARD = " ".join(["4111"] + ["1111"] * 3)


def test_card_numbers_are_redacted_before_capture() -> None:
    m = listening()
    effects = heard(m, f"It was charged to {TEST_CARD} yesterday")
    added = [e for e in effects if isinstance(e, AddToTranscript)]
    assert added and "4111" not in added[0].text and "[redacted]" in added[0].text


# ---- leave when asked ----------------------------------------------------------------------


@pytest.mark.parametrize("when", ["waiting", "announcing", "listening", "recapping"])
def test_objection_deletes_notes_and_leaves(when: str) -> None:
    m = machine()
    if when == "announcing":
        heard(m, f"{WAKE} introduce yourself")
    elif when in ("listening", "recapping"):
        m = listening()
        notes(m, COMMITMENT, seq=0)
        if when == "recapping":
            heard(m, f"{WAKE} recap")
    effects = heard(m, "Sorry, I don't consent to an AI on this call", final=False)
    assert DeleteNotes() in effects
    assert CancelAllTimers() in effects
    assert says(effects) == [scripts.OBJECTION]
    assert m.promises == ()
    assert finish(m, effects) == [EndCall("objection")]
    assert m.state is State.ENDED


def test_extractor_flagged_objection_also_leaves() -> None:
    m = listening()
    effects = list(m.handle(ObjectionDetected()))
    assert DeleteNotes() in effects


def test_leave_command_keeps_notes() -> None:
    m = listening()
    notes(m, COMMITMENT, seq=0)
    effects = heard(m, f"{WAKE} leave")
    assert DeleteNotes() not in effects
    assert says(effects) == [scripts.LEAVE_KEPT_NOTES]


def test_nothing_spoken_after_leaving() -> None:
    m = listening()
    finish(m, list(m.handle(KeyPressed("9"))))
    assert says(heard(m, f"{WAKE} recap")) == []
    assert list(m.handle(KeyPressed("1"))) == []


def test_session_limit_says_one_line_and_ends() -> None:
    m = listening()
    effects = list(m.handle(TimerFired(Timer.SESSION_LIMIT)))
    assert says(effects) == [scripts.SESSION_LIMIT]
    assert finish(m, effects) == [EndCall("session_limit")]


# ---- practice mode -------------------------------------------------------------------------


def test_practice_walkthrough() -> None:
    m = machine()
    intro = list(m.handle(KeyPressed("2")))
    rep = finish(m, intro)
    assert says(rep) == [scripts.PRACTICE_REP_LINES]
    assert any(isinstance(e, SwitchVoice) for e in rep)
    assert any(isinstance(e, AddToTranscript) for e in rep)  # the rep's lines go in directly
    prompt = finish(m, rep)
    assert says(prompt) == [scripts.practice_prompt_wake(WAKE)]
    finish(m, prompt)
    assert m.state is State.LISTENING

    notes(m, COMMITMENT, REQUIREMENT, seq=1)
    recap = heard(m, f"{WAKE} what did you get")
    assert scripts.PRACTICE_CORRECTION_HINT in says(recap)[0]
    finish(m, recap)
    heard(m, "the reference is four seven nine two")
    import dataclasses

    change = FieldChanged("p1", Field.REFERENCE, was_empty=False)
    corrected = dataclasses.replace(COMMITMENT, reference="4792")
    effects = notes(m, corrected, REQUIREMENT, seq=2, changes=(change,))
    assert says(effects) == [
        f"Changed. The reference is four seven nine two. {scripts.PRACTICE_CALLBACK_QUESTION}"
    ]
    finish(m, effects)
    effects = heard(m, "yes")
    assert RecordConsent(True) in effects
    assert SchedulePracticeCallback() in effects
    effects = list(m.handle(PracticeCallbackResult(None)))
    assert says(effects) == [scripts.PRACTICE_SCHEDULED]
    assert finish(m, effects) == [EndCall("practice_done")]


def test_practice_callback_refused_is_explained() -> None:
    m = machine()
    m._practice = m._practice.ASK_CALLBACK  # jump to the question
    effects = list(m.handle(PracticeCallbackResult("outside_hours")))
    assert "nine in the morning and eight in the evening" in says(effects)[0]


def test_restored_session_keeps_its_state_and_notes() -> None:
    m = SessionMachine(
        SessionConfig(
            wake_phrases=(WAKE,),
            zone=NY,
            known_caller=True,
            needs_time_zone=False,
            max_session_seconds=1200,
        )
    )
    m.restore([COMMITMENT], announced=True, practice=False)
    effects = m.start()
    assert effects == [StartTimer(Timer.SESSION_LIMIT, 1200)]
    assert m.state is State.LISTENING
    assert says(heard(m, f"{WAKE} what did you get"))[0].startswith("I heard an email")


def test_restored_before_announcement_waits_for_merge() -> None:
    m = SessionMachine(
        SessionConfig(
            wake_phrases=(WAKE,),
            zone=NY,
            known_caller=False,
            needs_time_zone=False,
            max_session_seconds=1200,
        )
    )
    m.restore([], announced=False, practice=False)
    m.start()
    assert m.state is State.WAITING_FOR_MERGE
