"""Turn a spoken due phrase into a timezone-aware datetime (AGENTS.md 8.4).

The extractor never does date arithmetic: it returns the words ("by noon tomorrow"), and this module
resolves them against the moment they were heard, in the user's timezone. Anything ambiguous, such
as "next Friday" or "soon", resolves to no date so the agent asks.

A date without a time resolves to the end of that day with `has_time=False`.
"""

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.domain.numbers import is_ordinal_token, small_number
from app.domain.promise import DueDate

_WEEKDAYS = {
    name: i
    for i, name in enumerate(
        ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    )
}
_MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
_MONTHS.update({abbr.lower(): i for i, abbr in enumerate(calendar.month_abbr) if abbr})
_MONTHS["sept"] = 9

# "later" is not here: "no later than Friday" is a firm date.
_VAGUE = frozenset({"soon", "asap", "shortly", "sometime", "eventually", "few", "couple"})
_DAY_PARTS = {"morning": time(12), "afternoon": time(17), "evening": time(20), "tonight": time(20)}
_PM_PARTS = frozenset({"afternoon", "evening", "tonight"})
_UNITS = {
    "minute": "minutes",
    "minutes": "minutes",
    "hour": "hours",
    "hours": "hours",
    "day": "days",
    "days": "days",
    "week": "weeks",
    "weeks": "weeks",
}
_TIME_LEADS = frozenset({"by", "at", "before", "until", "till"})
_END_OF_DAY = time(17)
_DATE_ONLY = time(23, 59)


@dataclass(frozen=True, slots=True)
class _DatePart:
    day: date | None
    ambiguous: bool = False


def resolve_due(text: str, now: datetime) -> DueDate:
    """Resolve `text` relative to `now`, which must be timezone-aware in the user's timezone."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    tokens = _tokens(text)
    if not tokens or _vague(tokens):
        return DueDate(None, ambiguous=True)

    relative = _relative(tokens, now)
    if relative is not None:
        return relative

    part = _date_part(tokens, now)
    if part.ambiguous:
        return DueDate(None, ambiguous=True)
    clock = _clock(tokens)

    if part.day is None and clock is None:
        return DueDate(None, ambiguous=True)
    day = part.day or now.date()
    at = datetime.combine(day, clock or _DATE_ONLY, tzinfo=now.tzinfo)
    if at < now - timedelta(minutes=1):
        return DueDate(None, ambiguous=True)  # "by four" said at five: which day?
    return DueDate(at, has_time=clock is not None)


def add_business_days(start: date, days: int) -> date:
    current = start
    while days > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current


def _tokens(text: str) -> list[str]:
    lowered = text.lower()
    lowered = re.sub(r"\b([ap])\.m\.?", r"\1m", lowered)
    lowered = lowered.replace("o'clock", "oclock").replace("o clock", "oclock")
    lowered = lowered.replace("mid-day", "midday")
    lowered = re.sub(r"(\d)\s*-\s*(\d)", r"\1 to \2", lowered)
    lowered = re.sub(r"(\d)(am|pm)\b", r"\1 \2", lowered)
    lowered = lowered.replace("-", " ")
    return re.findall(r"\d{1,2}:\d{2}|\d+(?:st|nd|rd|th)?|[a-z]+", lowered)


def _vague(tokens: list[str]) -> bool:
    if _VAGUE & set(tokens):
        return True
    for i, word in enumerate(tokens[:-1]):
        if word == "next" and (tokens[i + 1] in _WEEKDAYS or tokens[i + 1] in ("week", "month")):
            return True
    return "this" in tokens and "week" in tokens and "end" not in tokens


def _number_ending_at(tokens: list[str], end: int) -> int | None:
    """A number whose last word is just before `end`, such as "twenty four" before "hours"."""
    if end >= 1 and tokens[end - 1] in ("a", "an"):
        return 1
    for start in (end - 2, end - 1):
        if start < 0:
            continue
        parsed = small_number(tokens, start)
        if parsed is not None and parsed[1] == end:
            return parsed[0]
    return None


def _relative(tokens: list[str], now: datetime) -> DueDate | None:
    """ "in three days", "within 24 hours", "5 to 7 business days" (the later number)."""
    for j, word in enumerate(tokens):
        unit = _UNITS.get(word)
        if unit is None:
            continue
        business = j >= 1 and tokens[j - 1] in ("business", "working")
        count = _number_ending_at(tokens, j - 1 if business else j)
        if count is None:
            continue
        if unit in ("minutes", "hours"):
            return DueDate(now + timedelta(**{unit: count}), has_time=True)
        if unit == "weeks":
            day = now.date() + timedelta(weeks=count)
        elif business:
            day = add_business_days(now.date(), count)
        else:
            day = now.date() + timedelta(days=count)
        return DueDate(datetime.combine(day, _DATE_ONLY, tzinfo=now.tzinfo))
    return None


def _date_part(tokens: list[str], now: datetime) -> _DatePart:
    today = now.date()
    joined = " ".join(tokens)
    if "day after tomorrow" in joined:
        return _DatePart(today + timedelta(days=2))
    if "tomorrow" in tokens:
        return _DatePart(today + timedelta(days=1))
    if (
        "today" in tokens
        or "tonight" in tokens
        or re.search(r"\bthis (morning|afternoon|evening)\b", joined)
    ):
        return _DatePart(today)
    if re.search(r"\bend of (the |this )?month\b", joined):
        return _DatePart(today.replace(day=calendar.monthrange(today.year, today.month)[1]))
    if re.search(r"\bend of (the |this )?week\b", joined):
        if today.weekday() > 4:
            return _DatePart(None, ambiguous=True)
        return _DatePart(today + timedelta(days=4 - today.weekday()))
    if re.search(r"\b(end of (the )?(business )?day|close of business|cob|eod)\b", joined):
        return _DatePart(today)

    explicit = _month_day(tokens, today)
    weekday = next((t for t in tokens if t in _WEEKDAYS), None)
    if explicit.ambiguous:
        return explicit
    if explicit.day is not None:
        if weekday is not None and explicit.day.weekday() != _WEEKDAYS[weekday]:
            return _DatePart(None, ambiguous=True)
        return explicit

    day_of_month = _day_of_month(tokens)
    if weekday is not None:
        ahead = (_WEEKDAYS[weekday] - today.weekday()) % 7
        day = today + timedelta(days=ahead)
        if day_of_month is not None and day.day != day_of_month:
            return _DatePart(None, ambiguous=True)
        return _DatePart(day)
    if day_of_month is not None:
        return _next_day_of_month(today, day_of_month)
    return _DatePart(None)


def _month_day(tokens: list[str], today: date) -> _DatePart:
    """ "January 8th", "the 8th of January", "8 January 2027"."""
    for m, word in enumerate(tokens):
        month = _MONTHS.get(word)
        if month is None or (word == "may" and not _has_number_near(tokens, m)):
            continue
        day = None
        after = m + 1 + (1 if m + 1 < len(tokens) and tokens[m + 1] == "the" else 0)
        parsed = small_number(tokens, after)
        if parsed is not None and 1 <= parsed[0] <= 31:
            day, end = parsed
        else:
            end = m + 1
            before = m - 1 - (1 if m >= 1 and tokens[m - 1] == "of" else 0)
            for start in (before - 1, before):
                if start < 0:
                    continue
                parsed = small_number(tokens, start)
                if parsed is not None and parsed[1] == before + 1 and 1 <= parsed[0] <= 31:
                    day = parsed[0]
                    break
        if day is None:
            return _DatePart(None, ambiguous=True)
        year = (
            int(tokens[end]) if end < len(tokens) and re.fullmatch(r"20\d\d", tokens[end]) else None
        )
        try:
            candidate = date(year or today.year, month, day)
            if year is None and candidate < today:
                candidate = date(today.year + 1, month, day)
        except ValueError:
            return _DatePart(None, ambiguous=True)
        return _DatePart(candidate)
    return _DatePart(None)


def _has_number_near(tokens: list[str], i: int) -> bool:
    window = tokens[max(0, i - 2) : i + 3]
    return any(
        small_number(window, k) is not None for k in range(len(window)) if window[k] != "may"
    )


def _day_of_month(tokens: list[str]) -> int | None:
    """An ordinal after "the", as in "on the eighth" or "the 8th"."""
    for i, word in enumerate(tokens[:-1]):
        if word != "the":
            continue
        parsed = small_number(tokens, i + 1)
        if parsed is None or not 1 <= parsed[0] <= 31:
            continue
        value, end = parsed
        if is_ordinal_token(tokens[end - 1]):  # "the eighth", "the twenty first", "the 8th"
            return value
    return None


def _next_day_of_month(today: date, day: int) -> _DatePart:
    year, month = today.year, today.month
    for _ in range(2):
        try:
            candidate = date(year, month, day)
        except ValueError:
            candidate = None
        if candidate is not None and candidate >= today:
            return _DatePart(candidate)
        month = month % 12 + 1
        year += 1 if month == 1 else 0
    return _DatePart(None, ambiguous=True)


def _clock(tokens: list[str]) -> time | None:
    joined = " ".join(tokens)
    if "noon" in tokens or "midday" in tokens:
        return time(12)
    if "midnight" in tokens:
        return time(23, 59)
    if re.search(r"\b(end of (the )?(business )?day|close of business|cob|eod)\b", joined):
        return _END_OF_DAY

    part = next((t for t in tokens if t in _DAY_PARTS), None)
    for i, word in enumerate(tokens):
        hm = re.fullmatch(r"(\d{1,2}):(\d{2})", word)
        if hm:
            return _with_meridiem(int(hm.group(1)), int(hm.group(2)), tokens, i + 1, part)
        parsed = small_number(tokens, i)
        if parsed is None or not 1 <= parsed[0] <= 12 or is_ordinal_token(word):
            continue
        hour, end = parsed
        if end < len(tokens) and (tokens[end] in _UNITS or tokens[end] in _MONTHS):
            continue
        minute = 0
        minutes = small_number(tokens, end)
        if minutes is not None and 0 < minutes[0] < 60:
            after = minutes[1]
            if after >= len(tokens) or tokens[after] not in _UNITS:
                minute, end = minutes
        led = i > 0 and tokens[i - 1] in _TIME_LEADS
        if led or _meridiem_at(tokens, end) or tokens[end : end + 2] == ["in", "the"]:
            return _with_meridiem(hour, minute, tokens, end, part)
    return _DAY_PARTS.get(part) if part else None


def _meridiem_at(tokens: list[str], i: int) -> str | None:
    if i < len(tokens) and tokens[i] in ("am", "pm"):
        return tokens[i]
    if i < len(tokens) and tokens[i] == "oclock":
        return "oclock"
    return None


def _with_meridiem(
    hour: int, minute: int, tokens: list[str], i: int, part: str | None
) -> time | None:
    if not (0 <= hour <= 23 and 0 <= minute < 60):
        return None
    meridiem = _meridiem_at(tokens, i)
    if hour > 12:
        return time(hour, minute)
    if meridiem == "am" or (meridiem != "pm" and part == "morning"):
        return time(hour % 12, minute)
    if meridiem == "pm" or part in _PM_PARTS:
        return time(hour % 12 + 12, minute)
    # A bare hour on a business call: one to seven means the afternoon.
    if hour == 12:
        return time(12, minute)
    return time(hour + 12, minute) if hour <= 7 else time(hour, minute)
