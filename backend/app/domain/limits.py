"""Calling limits (product rule 8, AGENTS.md 7.5 and 10).

Consent, the kill switch, country limits and caps override every schedule, including practice.
"""

from dataclasses import dataclass
from enum import StrEnum

MAX_INBOUND_SESSIONS_PER_NUMBER_PER_DAY = 5
# Until the person answers a callback and agrees to more, a number gets one callback a day.
UNCONFIRMED_CALLBACKS_PER_DAY = 1
MAX_ATTEMPTS = 2  # the first call and at most one retry


class ConsentKind(StrEnum):
    CALLBACK = "callback"
    # Practice mode asks only for one demo callback; it never authorises real callbacks.
    PRACTICE_CALLBACK = "practice_callback"
    # The person answered a callback and agreed to talk: lifts the one-a-day limit.
    CALLBACK_CONFIRMED = "callback_confirmed"


# Recorded with each consent row so the wording someone agreed to can be traced.
CONSENT_SCRIPT_VERSION = "v1"


class Refusal(StrEnum):
    CALLBACKS_DISABLED = "callbacks_disabled"
    NO_CONSENT = "no_consent"
    COUNTRY_NOT_ALLOWED = "country_not_allowed"
    OUTSIDE_HOURS = "outside_hours"
    NO_TIME_ZONE = "no_time_zone"
    TOO_MANY_ATTEMPTS = "too_many_attempts"
    DAILY_CAP = "daily_cap"
    NUMBER_DAILY_CAP = "number_daily_cap"


@dataclass(frozen=True, slots=True)
class CallFacts:
    """Everything needed to decide whether one callback may be placed now."""

    callbacks_enabled: bool
    consent: bool
    country_allowed: bool
    has_time_zone: bool
    within_hours: bool
    attempt: int
    calls_today: int
    max_daily_calls: int
    confirmed: bool
    calls_today_to_number: int


def may_call(facts: CallFacts) -> Refusal | None:
    """None when the call is allowed, else the first reason it is not."""
    if not facts.callbacks_enabled:
        return Refusal.CALLBACKS_DISABLED
    if not facts.consent:
        return Refusal.NO_CONSENT
    if not facts.country_allowed:
        return Refusal.COUNTRY_NOT_ALLOWED
    if not facts.has_time_zone:
        return Refusal.NO_TIME_ZONE
    if facts.attempt > MAX_ATTEMPTS:
        return Refusal.TOO_MANY_ATTEMPTS
    if facts.calls_today >= facts.max_daily_calls:
        return Refusal.DAILY_CAP
    if not facts.confirmed and facts.calls_today_to_number >= UNCONFIRMED_CALLBACKS_PER_DAY:
        return Refusal.NUMBER_DAILY_CAP
    if not facts.within_hours:
        return Refusal.OUTSIDE_HOURS
    return None
