from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domain.limits import CallFacts, Refusal, may_call
from app.domain.phones import country_of, is_callable, single_time_zone
from app.domain.scheduling import JobKind, NoPlan, plan_check, plan_practice, plan_retry

NY = ZoneInfo("America/New_York")
THURSDAY = datetime(2027, 1, 7, 10, 30, tzinfo=NY)
NOON_FRIDAY = datetime(2027, 1, 8, 12, 0, tzinfo=NY)
FOUR_FRIDAY = datetime(2027, 1, 8, 16, 0, tzinfo=NY)


def local(moment: datetime | None) -> datetime | None:
    return moment.astimezone(NY) if moment else None


def test_explicit_time_checks_one_hour_later() -> None:
    plan = plan_check(
        due_at=NOON_FRIDAY, due_has_time=True, cutoff=FOUR_FRIDAY, now=THURSDAY, zone=NY
    )
    assert plan.kind is JobKind.CHECK
    assert local(plan.run_at) == datetime(2027, 1, 8, 13, 0, tzinfo=NY)  # the story's 1 pm call
    assert plan.run_at is not None and plan.run_at.tzinfo == UTC


def test_date_only_checks_next_morning_at_ten() -> None:
    plan = plan_check(
        due_at=NOON_FRIDAY.replace(hour=23, minute=59),
        due_has_time=False,
        cutoff=None,
        now=THURSDAY,
        zone=NY,
    )
    assert local(plan.run_at) == datetime(2027, 1, 9, 10, 0, tzinfo=NY)


def test_customer_cutoff_first_means_an_early_progress_check() -> None:
    due = datetime(2027, 1, 9, 23, 59, tzinfo=NY)
    plan = plan_check(due_at=due, due_has_time=False, cutoff=FOUR_FRIDAY, now=THURSDAY, zone=NY)
    assert plan.kind is JobKind.PROGRESS
    assert local(plan.run_at) == datetime(2027, 1, 8, 13, 0, tzinfo=NY)


def test_calls_stay_within_nine_to_eight() -> None:
    late = datetime(2027, 1, 8, 19, 30, tzinfo=NY)
    plan = plan_check(due_at=late, due_has_time=True, cutoff=None, now=THURSDAY, zone=NY)
    assert local(plan.run_at) == datetime(2027, 1, 9, 9, 0, tzinfo=NY)


def test_no_window_before_cutoff_is_said_not_promised() -> None:
    evening = datetime(2027, 1, 7, 19, 50, tzinfo=NY)
    due = datetime(2027, 1, 9, 23, 59, tzinfo=NY)
    cutoff = datetime(2027, 1, 7, 21, 0, tzinfo=NY)
    plan = plan_check(due_at=due, due_has_time=False, cutoff=cutoff, now=evening, zone=NY)
    assert plan.run_at is None
    assert plan.reason is NoPlan.NO_WINDOW_BEFORE_CUTOFF


def test_no_date_no_plan() -> None:
    plan = plan_check(due_at=None, due_has_time=False, cutoff=None, now=THURSDAY, zone=NY)
    assert plan.reason is NoPlan.NO_DATE


def test_practice_respects_calling_hours() -> None:
    assert plan_practice(now=THURSDAY, delay=timedelta(seconds=60), zone=NY).run_at is not None
    night = datetime(2027, 1, 7, 22, 0, tzinfo=NY)
    assert (
        plan_practice(now=night, delay=timedelta(seconds=60), zone=NY).reason
        is NoPlan.OUTSIDE_HOURS
    )


def test_one_retry_at_least_three_hours_later_while_useful() -> None:
    first = datetime(2027, 1, 8, 13, 0, tzinfo=NY)
    retry = plan_retry(first_run_at=first, now=first, cutoff=None, zone=NY)
    assert local(retry) == datetime(2027, 1, 8, 16, 0, tzinfo=NY)
    assert (
        plan_retry(
            first_run_at=first, now=first, cutoff=FOUR_FRIDAY - timedelta(minutes=30), zone=NY
        )
        is None
    )


def facts(**overrides: object) -> CallFacts:
    values: dict[str, object] = {
        "callbacks_enabled": True,
        "consent": True,
        "country_allowed": True,
        "has_time_zone": True,
        "within_hours": True,
        "attempt": 1,
        "calls_today": 0,
        "max_daily_calls": 100,
        "confirmed": False,
        "calls_today_to_number": 0,
    }
    values.update(overrides)
    return CallFacts(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("overrides", "refusal"),
    [
        ({}, None),
        ({"callbacks_enabled": False}, Refusal.CALLBACKS_DISABLED),
        ({"consent": False}, Refusal.NO_CONSENT),
        ({"country_allowed": False}, Refusal.COUNTRY_NOT_ALLOWED),
        ({"has_time_zone": False}, Refusal.NO_TIME_ZONE),
        ({"within_hours": False}, Refusal.OUTSIDE_HOURS),
        ({"attempt": 3}, Refusal.TOO_MANY_ATTEMPTS),
        ({"calls_today": 100}, Refusal.DAILY_CAP),
        ({"calls_today_to_number": 1}, Refusal.NUMBER_DAILY_CAP),
        ({"calls_today_to_number": 1, "confirmed": True}, None),
    ],
)
def test_limits(overrides: dict[str, object], refusal: Refusal | None) -> None:
    assert may_call(facts(**overrides)) is refusal


def test_kill_switch_beats_everything() -> None:
    assert may_call(facts(callbacks_enabled=False, consent=False)) is Refusal.CALLBACKS_DISABLED


def test_phone_helpers() -> None:
    assert is_callable("+12125550100")
    assert not is_callable("anonymous")
    assert country_of("+12125550100") == "US"
    assert single_time_zone("+12125550100") == "America/New_York"
