"""Phone numbers: validity, country and time zone (AGENTS.md 8.4 and 10)."""

import phonenumbers
from phonenumbers import timezone as phone_timezone


def _parse(e164: str) -> phonenumbers.PhoneNumber | None:
    try:
        number = phonenumbers.parse(e164, None)
    except phonenumbers.NumberParseException:
        return None
    return number if phonenumbers.is_valid_number(number) else None


def is_callable(e164: str) -> bool:
    """True for a valid number we could ring back. Withheld caller IDs are not."""
    return _parse(e164) is not None


def country_of(e164: str) -> str | None:
    number = _parse(e164)
    return phonenumbers.region_code_for_number(number) if number else None


def time_zones_of(e164: str) -> tuple[str, ...]:
    number = _parse(e164)
    if number is None:
        return ()
    zones = phone_timezone.time_zones_for_number(number)
    return tuple(z for z in zones if z != phone_timezone.UNKNOWN_TIMEZONE)


def single_time_zone(e164: str) -> str | None:
    """The time zone when the number points to exactly one, else None so the agent asks."""
    zones = time_zones_of(e164)
    return zones[0] if len(zones) == 1 else None
