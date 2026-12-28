"""When to call back to check a promise (AGENTS.md 8.4 "When to check" and 7.5 worker rules).

All inputs and outputs are timezone-aware. Times are worked out in the user's local zone and
returned in UTC.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, tzinfo
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CALL_WINDOW_START = time(9)
CALL_WINDOW_END = time(20)
DATE_ONLY_CHECK = time(10)
AFTER_EXPLICIT_TIME = timedelta(hours=1)
BEFORE_CUTOFF = timedelta(hours=3)
MIN_LEAD = timedelta(minutes=15)
RETRY_DELAY = timedelta(hours=3)
RETRY_USEFUL_FOR = timedelta(hours=24)


class JobKind(StrEnum):
    CHECK = "check"  # the promise is due: did it happen?
    PROGRESS = "progress"  # a customer cutoff comes first: check early, never call it broken
    PRACTICE = "practice"


class JobStatus(StrEnum):
    SCHEDULED = "scheduled"
    DIALING = "dialing"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNREACHED = "unreached"


# A job only moves forward, so duplicate or late status callbacks change nothing.
ACTIVE_JOB_STATUSES = frozenset({JobStatus.DIALING, JobStatus.IN_PROGRESS})
FINAL_JOB_STATUSES = frozenset(
    {JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED, JobStatus.UNREACHED}
)


class NoPlan(StrEnum):
    NO_DATE = "no_date"
    NO_WINDOW_BEFORE_CUTOFF = "no_window_before_cutoff"
    OUTSIDE_HOURS = "outside_hours"


@dataclass(frozen=True, slots=True)
class CheckPlan:
    run_at: datetime | None  # UTC
    kind: JobKind
    reason: NoPlan | None = None


def zone_of(name: str | None) -> ZoneInfo | None:
    """The named time zone, or None when it is missing or unknown."""
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def in_call_window(moment_local: datetime) -> bool:
    return CALL_WINDOW_START <= moment_local.time() < CALL_WINDOW_END


def next_window(moment_local: datetime) -> datetime:
    """The same moment if calls are allowed then, else the start of the next calling window."""
    if moment_local.time() < CALL_WINDOW_START:
        return moment_local.replace(hour=9, minute=0, second=0, microsecond=0)
    if moment_local.time() >= CALL_WINDOW_END:
        tomorrow = moment_local + timedelta(days=1)
        return tomorrow.replace(hour=9, minute=0, second=0, microsecond=0)
    return moment_local


def plan_check(
    *,
    due_at: datetime | None,
    due_has_time: bool,
    cutoff: datetime | None,
    now: datetime,
    zone: tzinfo,
) -> CheckPlan:
    """Pick when to check one company commitment.

    `cutoff` is the earliest customer deadline from the same call, if any.
    """
    if due_at is None:
        return CheckPlan(None, JobKind.CHECK, NoPlan.NO_DATE)
    now_local = now.astimezone(zone)
    due_local = due_at.astimezone(zone)
    cutoff_local = cutoff.astimezone(zone) if cutoff else None

    if due_has_time:
        target = due_local + AFTER_EXPLICIT_TIME
    else:
        target = (due_local + timedelta(days=1)).replace(
            hour=DATE_ONLY_CHECK.hour, minute=0, second=0, microsecond=0
        )
    target = max(target, now_local + MIN_LEAD)
    kind = JobKind.CHECK

    if cutoff_local is not None and cutoff_local > now_local and target > cutoff_local:
        # Waiting would miss the customer's deadline: check progress early instead.
        target = max(cutoff_local - BEFORE_CUTOFF, now_local + MIN_LEAD)
        kind = JobKind.PROGRESS

    target = next_window(target)
    if kind is JobKind.PROGRESS and cutoff_local is not None and target >= cutoff_local:
        return CheckPlan(None, kind, NoPlan.NO_WINDOW_BEFORE_CUTOFF)
    return CheckPlan(target.astimezone(UTC), kind)


def plan_practice(*, now: datetime, delay: timedelta, zone: tzinfo) -> CheckPlan:
    run_at = now + delay
    if not in_call_window(run_at.astimezone(zone)):
        return CheckPlan(None, JobKind.PRACTICE, NoPlan.OUTSIDE_HOURS)
    return CheckPlan(run_at.astimezone(UTC), JobKind.PRACTICE)


def plan_retry(
    *,
    first_run_at: datetime,
    now: datetime,
    cutoff: datetime | None,
    zone: tzinfo,
) -> datetime | None:
    """At most one retry, at least three hours later, only while it is still useful."""
    target = next_window((now + RETRY_DELAY).astimezone(zone))
    useful_until = cutoff if cutoff is not None else first_run_at + RETRY_USEFUL_FOR
    if target >= useful_until:
        return None
    return target.astimezone(UTC)
