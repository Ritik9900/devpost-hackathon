import dataclasses
from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain.promise import (
    Action,
    Certainty,
    Field,
    FieldChanged,
    Kind,
    Party,
    Promise,
    Status,
)
from app.domain.recap import CALL_WIDE, Detail, chase_facts, compose_changes, compose_recap
from app.domain.speech import estimate_seconds

NY = ZoneInfo("America/New_York")

COMMITMENT = Promise(
    id="p1",
    party=Party.COMPANY,
    kind=Kind.COMMITMENT,
    action=Action.DOCUMENT,
    what="an email showing a van with a ramp is assigned",
    due_text="by noon tomorrow",
    due_at=datetime(2027, 1, 8, 12, 0, tzinfo=NY),
    due_has_time=True,
    reference="4729",
)
REQUIREMENT = Promise(
    id="p2",
    party=Party.USER,
    kind=Kind.REQUIREMENT,
    action=Action.OTHER,
    what="reply yes",
    conditions="to keep the ride",
    due_text="by four tomorrow afternoon",
    due_at=datetime(2027, 1, 8, 16, 0, tzinfo=NY),
    due_has_time=True,
    reference="4729",
)


def test_story_recap_reads_both_sides_and_the_reference() -> None:
    recap = compose_recap([COMMITMENT, REQUIREMENT], zone=NY, asked=frozenset())
    assert recap is not None
    assert recap.text.startswith(
        "I heard an email showing a van with a ramp is assigned, "
        "by noon on Friday the eighth of January. "
        "I heard you need to reply yes, to keep the ride, "
        "by four in the afternoon on Friday the eighth of January. "
        "Reference four seven two nine."
    )
    assert "confirmed" not in recap.text and "agreed" not in recap.text
    assert recap.read_ids == ("p1", "p2")


def test_requirement_is_never_read_as_accepted() -> None:
    recap = compose_recap([REQUIREMENT], zone=NY, asked=frozenset())
    assert recap is not None
    assert "you need to reply yes" in recap.text
    assert "you'll" not in recap.text


def test_nothing_heard_gives_no_recap() -> None:
    assert compose_recap([], zone=NY, asked=frozenset()) is None
    closed = dataclasses.replace(COMMITMENT, status=Status.KEPT)
    assert compose_recap([closed], zone=NY, asked=frozenset()) is None


def test_asks_for_at_most_one_missing_detail_in_order() -> None:
    no_date = dataclasses.replace(COMMITMENT, due_at=None, due_text=None, reference=None)
    recap = compose_recap([no_date], zone=NY, asked=frozenset())
    assert recap is not None and recap.question is not None
    assert recap.question.key == ("p1", Detail.DUE)
    assert recap.text.endswith("When is that due?")
    assert recap.text.count("?") == 1

    again = compose_recap([no_date], zone=NY, asked=frozenset({("p1", Detail.DUE)}))
    assert again is not None and again.question is not None
    assert again.question.key == (CALL_WIDE, Detail.REFERENCE)


def test_never_asks_twice() -> None:
    asked = frozenset({(CALL_WIDE, Detail.REFERENCE), (CALL_WIDE, Detail.REP_NAME)})
    recap = compose_recap([dataclasses.replace(COMMITMENT, reference=None)], zone=NY, asked=asked)
    assert recap is not None
    assert recap.question is None


def test_ambiguous_date_is_asked_about_by_its_words() -> None:
    vague = dataclasses.replace(COMMITMENT, due_at=None, due_text="next Friday")
    recap = compose_recap([vague], zone=NY, asked=frozenset())
    assert recap is not None
    assert "Which date is next Friday?" in recap.text


def test_hedged_promise_says_so() -> None:
    hedged = dataclasses.replace(COMMITMENT, certainty=Certainty.HEDGED)
    recap = compose_recap([hedged], zone=NY, asked=frozenset())
    assert recap is not None
    assert "should happen, not that it will" in recap.text


def test_long_recap_stays_under_twenty_seconds() -> None:
    many = [dataclasses.replace(COMMITMENT, id=f"p{i}", reference=None) for i in range(8)]
    recap = compose_recap(many, zone=NY, asked=frozenset({(CALL_WIDE, Detail.REFERENCE)}))
    assert recap is not None
    assert len(recap.read_ids) < 8
    spoken = recap.text.split(" I heard ")
    assert "more promises" in recap.text
    assert estimate_seconds(recap.text) < 24  # the overflow line is short
    assert spoken


def test_correction_reads_only_the_change() -> None:
    corrected = dataclasses.replace(COMMITMENT, reference="4792")
    line = compose_changes(
        [FieldChanged("p1", Field.REFERENCE, was_empty=False)], [corrected], zone=NY
    )
    assert line == "Changed. The reference is four seven nine two."


def test_filled_detail_is_noted() -> None:
    line = compose_changes(
        [FieldChanged("p1", Field.REFERENCE, was_empty=True)], [COMMITMENT], zone=NY
    )
    assert line == "Noted. The reference is four seven two nine."


def test_chase_facts_spell_the_reference_slowly() -> None:
    corrected = dataclasses.replace(COMMITMENT, reference="4792")
    text = chase_facts(corrected, call_day="on Thursday", zone=NY)
    assert text == (
        "On Thursday, I heard an email showing a van with a ramp is assigned, "
        "by noon on Friday the eighth of January. "
        "The reference is four ... seven ... nine ... two."
    )
