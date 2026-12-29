import pytest

from app.domain.answers import Outcome, classify_outcome, is_bare_answer, time_zone_answer, yes_no


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Yes", True),
        ("yeah sure", True),
        ("Yes, it's me, go ahead", True),
        ("No", False),
        ("no thanks", False),
        ("please don't", False),
        ("I'm not sure", None),
        ("what?", None),
    ],
)
def test_yes_no(text: str, answer: bool | None) -> None:
    assert yes_no(text) is answer


@pytest.mark.parametrize(
    ("text", "outcome"),
    [
        ("The email came. It just says ride booked.", Outcome.PARTIAL),
        ("It doesn't say anything about a ramp", Outcome.PARTIAL),
        ("Yes, it came and it names the ramp van", Outcome.KEPT),
        ("Yes it does", Outcome.KEPT),
        ("No, nothing yet", Outcome.BROKEN),
        ("It hasn't arrived", Outcome.BROKEN),
        ("I haven't checked", Outcome.NOT_CHECKED),
        ("Not now, I'm driving", Outcome.NOT_CHECKED),
        ("Stop calling me", Outcome.STOP),
        ("Wrong number", Outcome.WRONG_PERSON),
        ("hmm", Outcome.UNCLEAR),
        # The simulated customer's answers for every scenario (app/simulation/scenarios.py).
        ("Only 89 dollars did.", Outcome.PARTIAL),
        ("They came, but late.", Outcome.PARTIAL),
        ("Nobody came.", Outcome.BROKEN),
        ("Only one did.", Outcome.PARTIAL),
        ("Neither did.", Outcome.BROKEN),
        ("They wrote, but only to ask for more photos.", Outcome.PARTIAL),
        ("Yes, both of them.", Outcome.KEPT),
        ("Yes, on time.", Outcome.KEPT),
    ],
)
def test_classify_outcome(text: str, outcome: Outcome) -> None:
    assert classify_outcome(text) is outcome


def test_new_date_needs_a_date() -> None:
    text = "They said it's now coming Monday"
    assert classify_outcome(text, mentions_date=True) is Outcome.OTHER_DATE


def test_bare_answers() -> None:
    assert is_bare_answer("yes, that's right")
    assert is_bare_answer("thanks")
    assert not is_bare_answer("no, it's four seven nine two")


def test_time_zones() -> None:
    assert time_zone_answer("Eastern") == "America/New_York"
    assert time_zone_answer("pacific time") == "America/Los_Angeles"
    assert time_zone_answer("I don't know") is None


def test_every_simulated_answer_is_understood() -> None:
    from app.simulation.scenarios import SCENARIOS

    for scenario in SCENARIOS.values():
        for outcome, said in scenario.answers.items():
            assert classify_outcome(said).value == outcome.value, (scenario.id, said)
