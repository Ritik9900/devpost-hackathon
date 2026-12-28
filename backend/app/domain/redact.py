"""Redact sensitive numbers before text is kept in memory or sent to the LLM (AGENTS.md 8.1, 8.5).

Digit redaction catches card-like (Luhn-valid) and SSN-like numbers. Numbers transcribed as words
are converted to digits first, so "four one one one ..." is caught too. Turns that mention card
numbers, PINs, passwords or one-time codes are dropped entirely, together with the next turn,
because the number itself often arrives in the following turn.
"""

import re

from app.domain.commands import contains, words

_CARD = re.compile(r"\d(?:[ -]?\d){12,18}")
_SSN = re.compile(r"\b\d{3}[ -]\d{2}[ -]\d{4}\b")
_DIGIT_WORDS = {
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}
_SPELLED_RUN = re.compile(
    r"\b(?:(?:" + "|".join(_DIGIT_WORDS) + r")[\s,-]+){8,}(?:" + "|".join(_DIGIT_WORDS) + r")\b",
    re.IGNORECASE,
)
_SENSITIVE = (
    "card number",
    "credit card",
    "debit card",
    "pin",
    "pin number",
    "password",
    "passcode",
    "one time code",
    "one-time code",
    "verification code",
    "security code",
    "cvv",
    "social security",
    "ssn",
)


def _luhn(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        digit = int(ch)
        if i % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def _spelled_is_sensitive(match: re.Match[str]) -> bool:
    digits = "".join(_DIGIT_WORDS[w] for w in re.findall(r"[a-z]+", match.group().lower()))
    return len(digits) == 9 or (13 <= len(digits) <= 19 and _luhn(digits))


def redact(text: str) -> str:
    def card(match: re.Match[str]) -> str:
        return "[redacted]" if _luhn(re.sub(r"\D", "", match.group())) else match.group()

    def spelled(match: re.Match[str]) -> str:
        return "[redacted]" if _spelled_is_sensitive(match) else match.group()

    text = _SPELLED_RUN.sub(spelled, text)
    return _SSN.sub("[redacted]", _CARD.sub(card, text))


def is_sensitive_turn(text: str) -> bool:
    spoken = words(text.replace("-", " "))
    return any(contains(spoken, phrase.replace("-", " ")) for phrase in _SENSITIVE)
