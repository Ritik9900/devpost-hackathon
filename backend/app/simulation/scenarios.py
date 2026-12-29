"""The five fictional calls and four twists (mirrors frontend/src/domain/scenarios.ts)."""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from app.domain.due_dates import add_business_days


class Twist(StrEnum):
    WRONG_REFERENCE = "wrong-reference"
    NO_DATE = "no-date"
    HEDGED = "hedged"
    OBJECTS = "objects"


class Outcome(StrEnum):
    KEPT = "kept"
    PARTIAL = "partial"
    BROKEN = "broken"


@dataclass(frozen=True, slots=True)
class Scenario:
    id: str
    company: str
    greeting: str
    problem: str
    question: str
    promise: str  # "{day}" is replaced with "tomorrow" or a weekday
    promise_without_date: str
    promise_hedged: str
    date_answer: str
    working_days: int
    reference_name: str
    wrong_reference: str
    right_reference: str
    check: str
    answers: dict[Outcome, str]  # what the customer says on the follow-up call


def _on(day: str) -> str:
    return day if day == "tomorrow" else f"on {day}"


SCENARIOS: dict[str, Scenario] = {
    "refund": Scenario(
        id="refund",
        company="an online store",
        greeting="Hello, customer support. How can I help?",
        problem="My return arrived last week, but the refund hasn't.",
        question="When will I get the money?",
        promise="We'll refund the full 129 dollars to your card by {day}.",
        promise_without_date="We'll refund the full 129 dollars to your card.",
        promise_hedged="The full 129 dollars should reach your card by {day}.",
        date_answer="It will be there by {day}.",
        working_days=2,
        reference_name="reference",
        wrong_reference="4729",
        right_reference="4792",
        check="Did the full 129 dollars arrive on your card?",
        answers={
            Outcome.KEPT: "Yes, all of it.",
            Outcome.PARTIAL: "Only 89 dollars did.",
            Outcome.BROKEN: "Nothing came.",
        },
    ),
    "repair": Scenario(
        id="repair",
        company="a letting agent",
        greeting="Hello, lettings. How can I help?",
        problem="The kitchen tap has been leaking for a week.",
        question="When can someone come?",
        promise="A plumber will be with you before noon {on_day}, so please be home.",
        promise_without_date="We'll send a plumber to you, so please be home.",
        promise_hedged="A plumber should be with you before noon {on_day}, so please be home.",
        date_answer="Before noon {on_day}.",
        working_days=1,
        reference_name="job number",
        wrong_reference="3301",
        right_reference="3310",
        check="Did the plumber come before noon?",
        answers={
            Outcome.KEPT: "Yes, on time.",
            Outcome.PARTIAL: "They came, but late.",
            Outcome.BROKEN: "Nobody came.",
        },
    ),
    "delivery": Scenario(
        id="delivery",
        company="a furniture shop",
        greeting="Hello, deliveries. How can I help?",
        problem="My two boxes should have been here last week.",
        question="When will they get here?",
        promise="Both boxes will reach you by {day}.",
        promise_without_date="We'll deliver both boxes to you.",
        promise_hedged="Both boxes should reach you by {day}.",
        date_answer="By {day}.",
        working_days=3,
        reference_name="order number",
        wrong_reference="6240",
        right_reference="6204",
        check="Did both boxes arrive?",
        answers={
            Outcome.KEPT: "Yes, both of them.",
            Outcome.PARTIAL: "Only one did.",
            Outcome.BROKEN: "Neither did.",
        },
    ),
    "claim": Scenario(
        id="claim",
        company="an insurer",
        greeting="Hello, claims. How can I help?",
        problem="I haven't heard anything about my claim for two weeks.",
        question="When will you decide?",
        promise="Send the photos today and you'll have a decision by {day}.",
        promise_without_date="Send the photos today and you'll have a decision.",
        promise_hedged="Send the photos today and you should have a decision by {day}.",
        date_answer="By {day}.",
        working_days=3,
        reference_name="claim number",
        wrong_reference="5581",
        right_reference="5518",
        check="Did they send you a decision?",
        answers={
            Outcome.KEPT: "Yes, they did.",
            Outcome.PARTIAL: "They wrote, but only to ask for more photos.",
            Outcome.BROKEN: "I've heard nothing.",
        },
    ),
    "ride": Scenario(
        id="ride",
        company="a transport firm",
        greeting="Hello, bookings. How can I help?",
        problem="My father's ride lists a standard car, and he uses a wheelchair.",
        question="How will I know it's the right van?",
        promise=(
            "We'll email you by noon {on_day}, showing a van with a ramp. "
            "To keep the ride, reply yes by four that day."
        ),
        promise_without_date=(
            "We'll email you, showing a van with a ramp. To keep the ride, reply yes."
        ),
        promise_hedged=(
            "You should get an email by noon {on_day}, showing a van with a ramp. "
            "To keep the ride, reply yes by four that day."
        ),
        date_answer="By noon {on_day}.",
        working_days=1,
        reference_name="reference",
        wrong_reference="4168",
        right_reference="4186",
        check="Does the email say a van with a ramp was assigned?",
        answers={
            Outcome.KEPT: "Yes, it does.",
            Outcome.PARTIAL: "It just says ride booked.",
            Outcome.BROKEN: "No email came.",
        },
    ),
}


def day_word(today: date, working_days: int) -> str:
    """ "tomorrow", or the weekday the promise falls on."""
    day = add_business_days(today, working_days)
    return "tomorrow" if day == today + timedelta(days=1) else f"{day:%A}"


def fill(template: str, day: str) -> str:
    return template.format(day=day, on_day=_on(day))
