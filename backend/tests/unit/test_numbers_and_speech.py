from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.domain.numbers import cardinal, digits_spoken, ordinal, spoken_numbers
from app.domain.speech import (
    estimate_seconds,
    spoken_date,
    spoken_day,
    spoken_due,
    spoken_money,
    spoken_time,
)

NY = ZoneInfo("America/New_York")


@pytest.mark.parametrize(
    ("n", "words"),
    [
        (0, "zero"),
        (7, "seven"),
        (42, "forty-two"),
        (100, "one hundred"),
        (4729, "four thousand seven hundred twenty-nine"),
        (1_000_000, "one million"),
    ],
)
def test_cardinal(n: int, words: str) -> None:
    assert cardinal(n) == words


@pytest.mark.parametrize(
    ("n", "words"),
    [(1, "first"), (8, "eighth"), (12, "twelfth"), (21, "twenty-first"), (30, "thirtieth")],
)
def test_ordinal(n: int, words: str) -> None:
    assert ordinal(n) == words


def test_reference_is_read_digit_by_digit() -> None:
    assert digits_spoken("4792") == "four seven nine two"
    assert digits_spoken("4792", slow=True) == "four ... seven ... nine ... two"
    assert digits_spoken("AB-12") == "A B one two"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("your reference is four seven two nine", "4729"),
        ("forty seven ninety two", "4792"),
        ("4 7 9 2", "4792"),
        ("it's 4792", "4792"),
        ("forty dollars", "40"),
        ("$40.50", "40.50"),
        ("one hundred and twenty dollars", "120"),
        ("four oh seven", "407"),
    ],
)
def test_spoken_numbers(text: str, expected: str) -> None:
    assert expected in spoken_numbers(text)


def test_spoken_numbers_does_not_invent() -> None:
    assert "4792" not in spoken_numbers("four seven two nine")


def test_dates_and_times_as_words() -> None:
    friday_noon = datetime(2027, 1, 8, 12, 0, tzinfo=NY)
    assert spoken_date(friday_noon) == "Friday the eighth of January"
    assert spoken_time(friday_noon) == "noon"
    assert spoken_time(datetime(2027, 1, 8, 16, 0, tzinfo=NY)) == "four in the afternoon"
    assert spoken_time(datetime(2027, 1, 8, 9, 5, tzinfo=NY)) == "nine oh five in the morning"
    assert spoken_due(friday_noon, has_time=True) == "noon on Friday the eighth of January"
    assert spoken_due(friday_noon, has_time=False) == "Friday the eighth of January"


def test_spoken_day_of_earlier_call() -> None:
    now = datetime(2027, 1, 8, 13, 0, tzinfo=NY)
    assert spoken_day(datetime(2027, 1, 8, 9, 0, tzinfo=NY), now=now) == "earlier today"
    assert spoken_day(datetime(2027, 1, 7, 10, 0, tzinfo=NY), now=now) == "on Thursday"
    assert spoken_day(datetime(2027, 1, 5, 10, 0, tzinfo=NY), now=now) == "on Tuesday"
    assert (
        spoken_day(datetime(2026, 12, 20, tzinfo=NY), now=now)
        == "on Sunday the twentieth of December"
    )


@pytest.mark.parametrize(
    ("minor", "currency", "words"),
    [
        (4000, "USD", "forty dollars"),
        (4250, "USD", "forty-two dollars and fifty cents"),
        (100, "GBP", "one pound"),
        (1500, "XYZ", "fifteen XYZ"),
    ],
)
def test_money(minor: int, currency: str, words: str) -> None:
    assert spoken_money(minor, currency) == words


def test_speech_estimate() -> None:
    assert estimate_seconds("one two three four five") == pytest.approx(3.0)
