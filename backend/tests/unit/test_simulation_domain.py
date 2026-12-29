"""Personas for the Gemini voices, the scenario catalog and the notes the call screen draws."""

import dataclasses
from datetime import date

import pytest

from app.domain.persona import Role
from app.services.simulation import notes_payload
from app.simulation.personas import (
    company_persona,
    customer_persona,
    default_company_persona,
    followup_persona,
)
from app.simulation.scenarios import SCENARIOS, Outcome, Twist, day_word, fill
from tests.conftest import WAKE
from tests.unit.test_recap import COMMITMENT, REQUIREMENT

RIDE = SCENARIOS["ride"]


def test_catalog_matches_the_website() -> None:
    assert set(SCENARIOS) == {"refund", "repair", "delivery", "claim", "ride"}
    assert {t.value for t in Twist} == {"wrong-reference", "no-date", "hedged", "objects"}


def test_day_word() -> None:
    thursday = date(2027, 1, 7)
    assert day_word(thursday, 1) == "tomorrow"
    assert day_word(thursday, 2) == "Monday"
    assert fill(RIDE.promise, "tomorrow").startswith("We'll email you by noon tomorrow")
    assert fill(RIDE.promise, "Monday").startswith("We'll email you by noon on Monday")


def test_company_persona_reads_the_wrong_reference_then_corrects_it() -> None:
    persona = company_persona(
        RIDE, Twist.WRONG_REFERENCE, day="tomorrow", voice="Kore", previous_reference=None
    )
    assert persona.role is Role.COMPANY and persona.voice == "Kore"
    assert RIDE.greeting in persona.instructions
    assert "four one six eight" in persona.instructions  # numbers as words, as on a phone
    assert "Sorry, I read that out wrong. It's four one eight six." in persona.instructions
    assert persona.opening  # the company answers the phone first


@pytest.mark.parametrize(
    ("twist", "expected"),
    [
        (Twist.NO_DATE, "By noon tomorrow."),
        (Twist.HEDGED, "You should get an email"),
        (Twist.OBJECTS, "I'd rather not have an AI on this call"),
    ],
)
def test_company_persona_twists(twist: Twist, expected: str) -> None:
    persona = company_persona(RIDE, twist, day="tomorrow", voice="Kore", previous_reference=None)
    assert expected in persona.instructions


def test_every_persona_admits_it_is_simulated_when_asked() -> None:
    personas = [
        company_persona(RIDE, Twist.HEDGED, day="tomorrow", voice="v", previous_reference="4186"),
        customer_persona(RIDE, wake_phrase=WAKE, time_zone_name="Eastern", voice="v"),
        followup_persona(RIDE, Outcome.PARTIAL, voice="v"),
        default_company_persona(day="tomorrow", voice="v"),
    ]
    for persona in personas:
        text = " ".join(persona.instructions.split())  # the prompt wraps its lines
        assert "simulated voice for a test call" in text
        assert "fictional" in text


def test_customer_persona_uses_the_wake_phrase_and_consents() -> None:
    persona = customer_persona(RIDE, wake_phrase=WAKE, time_zone_name="Pacific", voice="Zephyr")
    assert persona.role is Role.CUSTOMER and persona.opening is None  # waits for the company
    assert f'"{WAKE}, introduce yourself."' in persona.instructions
    assert f'"{WAKE}, what did you get?"' in persona.instructions
    assert '"Pacific."' in persona.instructions


def test_followup_persona_gives_the_partial_answer() -> None:
    persona = followup_persona(RIDE, Outcome.PARTIAL, voice="Zephyr")
    assert "It just says ride booked." in persona.instructions
    assert persona.opening


def test_notes_payload_matches_the_call_screen() -> None:
    notes = notes_payload([COMMITMENT, REQUIREMENT], previous_reference="4729")
    assert notes == {
        "what": "An email showing a van with a ramp is assigned",
        "due": {"at": "2027-01-08T17:00:00+00:00", "hasTime": True},
        "need": "Reply yes, to keep the ride",
        "reference": "4729",
        "previousReference": "4729",
        "hedged": False,
    }
    assert notes_payload([], None) is None
    only_company = notes_payload([dataclasses.replace(COMMITMENT, reference=None)], None)
    assert only_company is not None and only_company["need"] == "Nothing"
