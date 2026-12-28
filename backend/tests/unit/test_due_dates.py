from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.domain.due_dates import add_business_days, resolve_due

NY = ZoneInfo("America/New_York")
# Thursday 7 January 2027, 10:30 in New York: the story's first call.
THURSDAY = datetime(2027, 1, 7, 10, 30, tzinfo=NY)


def at(text: str, now: datetime = THURSDAY) -> tuple[str | None, bool]:
    due = resolve_due(text, now)
    return (due.at.strftime("%a %Y-%m-%d %H:%M") if due.at else None), due.has_time


@pytest.mark.parametrize(
    ("text", "expected", "has_time"),
    [
        ("by noon tomorrow", "Fri 2027-01-08 12:00", True),
        ("by four tomorrow afternoon", "Fri 2027-01-08 16:00", True),
        ("by Friday", "Fri 2027-01-08 23:59", False),
        ("within 5 business days", "Thu 2027-01-14 23:59", False),
        ("5 to 7 business days", "Mon 2027-01-18 23:59", False),
        ("five to seven business days", "Mon 2027-01-18 23:59", False),
        ("in three days", "Sun 2027-01-10 23:59", False),
        ("within 24 hours", "Fri 2027-01-08 10:30", True),
        ("by the end of the month", "Sun 2027-01-31 23:59", False),
        ("by end of day", "Thu 2027-01-07 17:00", True),
        ("January 8th", "Fri 2027-01-08 23:59", False),
        ("the 8th of January", "Fri 2027-01-08 23:59", False),
        ("by Friday the eighth", "Fri 2027-01-08 23:59", False),
        ("by 4pm", "Thu 2027-01-07 16:00", True),
        ("by four thirty", "Thu 2027-01-07 16:30", True),
        ("no later than Monday", "Mon 2027-01-11 23:59", False),
        ("by the twenty first", "Thu 2027-01-21 23:59", False),
        ("in a week", "Thu 2027-01-14 23:59", False),
    ],
)
def test_resolves(text: str, expected: str, has_time: bool) -> None:
    assert at(text) == (expected, has_time)


@pytest.mark.parametrize(
    "text",
    [
        "next Friday",  # this coming one, or the one after?
        "soon",
        "shortly",
        "in a few days",
        "by Friday the ninth",  # the eighth is the Friday
        "by 9am",  # already past today: which day?
        "",
    ],
)
def test_ambiguous_dates_are_left_empty(text: str) -> None:
    due = resolve_due(text, THURSDAY)
    assert due.at is None
    assert due.ambiguous


def test_result_is_timezone_aware_in_user_zone() -> None:
    due = resolve_due("by noon tomorrow", THURSDAY)
    assert due.at is not None
    assert due.at.tzinfo == NY


def test_naive_now_is_refused() -> None:
    with pytest.raises(ValueError):
        resolve_due("tomorrow", datetime(2027, 1, 7, 10, 30))


def test_month_rolls_into_next_year() -> None:
    december = datetime(2026, 12, 28, 10, 0, tzinfo=NY)
    assert at("January 8th", december) == ("Fri 2027-01-08 23:59", False)


def test_business_days_skip_weekends() -> None:
    assert add_business_days(date(2027, 1, 8), 1) == date(2027, 1, 11)
