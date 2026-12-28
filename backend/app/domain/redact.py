"""Redact card-like and SSN-like numbers (AGENTS.md 8.5).

Not used by the milestone 0 spike, which stores no text. Kept with its tests for milestone 2.
"""

import re

_CARD = re.compile(r"\d(?:[ -]?\d){12,18}")
_SSN = re.compile(r"\b\d{3}[ -]\d{2}[ -]\d{4}\b")


def _luhn(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        digit = int(ch)
        if i % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def redact(text: str) -> str:
    def card(match: re.Match[str]) -> str:
        return "[redacted]" if _luhn(re.sub(r"\D", "", match.group())) else match.group()

    return _SSN.sub("[redacted]", _CARD.sub(card, text))
