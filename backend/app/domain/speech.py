"""Dates, times and money written as words for the voice (AGENTS.md 4.2 and 8.4)."""

from datetime import datetime

from app.domain.numbers import cardinal, ordinal

WORDS_PER_SECOND = 2.5

_CURRENCIES: dict[str, tuple[str, str, str, str]] = {
    # code: (major singular, major plural, minor singular, minor plural)
    "USD": ("dollar", "dollars", "cent", "cents"),
    "CAD": ("Canadian dollar", "Canadian dollars", "cent", "cents"),
    "EUR": ("euro", "euros", "cent", "cents"),
    "GBP": ("pound", "pounds", "penny", "pence"),
    "INR": ("rupee", "rupees", "paisa", "paise"),
}


def estimate_seconds(text: str) -> float:
    """AGENTS.md 7.4 fallback: 2.5 words per second plus one second."""
    return len(text.split()) / WORDS_PER_SECOND + 1.0


def spoken_date(moment: datetime) -> str:
    """ "Friday the eighth of January"."""
    return f"{moment:%A} the {ordinal(moment.day)} of {moment:%B}"


def spoken_time(moment: datetime) -> str:
    """ "noon", "midnight", "four in the afternoon", "nine thirty in the morning"."""
    hour, minute = moment.hour, moment.minute
    if minute == 0 and hour == 12:
        return "noon"
    if minute == 0 and hour == 0:
        return "midnight"
    clock = cardinal(hour % 12 or 12)
    if minute:
        clock += f" {'oh ' if minute < 10 else ''}{cardinal(minute)}"
    if hour < 12:
        part = "in the morning"
    elif hour < 17:
        part = "in the afternoon"
    else:
        part = "in the evening"
    return f"{clock} {part}"


def spoken_due(moment: datetime, *, has_time: bool) -> str:
    """The full date, with the time when one was given: "noon on Friday the eighth of January"."""
    date = spoken_date(moment)
    return f"{spoken_time(moment)} on {date}" if has_time else date


def spoken_day(moment: datetime, *, now: datetime) -> str:
    """When an earlier call happened, as a phrase that can start a sentence.

    "earlier today", "on Thursday" within the last six days, else "on Friday the eighth of January".
    """
    days_ago = (now.date() - moment.date()).days
    if days_ago == 0:
        return "earlier today"
    if 0 < days_ago < 7:
        return f"on {moment:%A}"
    return f"on {spoken_date(moment)}"


def spoken_money(amount_minor: int, currency: str | None) -> str:
    """4250 USD -> "forty-two dollars and fifty cents". Unknown currencies keep their code."""
    major, minor = divmod(abs(amount_minor), 100)
    names = _CURRENCIES.get((currency or "").upper())
    if names is None:
        unit = f" {currency}" if currency else ""
        cents = f" point {cardinal(minor)}" if minor else ""
        return f"{cardinal(major)}{cents}{unit}"
    major_one, major_many, minor_one, minor_many = names
    text = f"{cardinal(major)} {major_one if major == 1 else major_many}"
    if minor:
        text += f" and {cardinal(minor)} {minor_one if minor == 1 else minor_many}"
    return text
