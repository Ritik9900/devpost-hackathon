"""Wake phrase detection and command parsing (AGENTS.md 4.3 and 8.5)."""

import re
from collections.abc import Iterable
from difflib import SequenceMatcher
from enum import StrEnum

_WORD = re.compile(r"[a-z0-9']+")


class Command(StrEnum):
    START = "start"
    RECAP = "recap"
    ADD = "add"
    CORRECT = "correct"
    LEAVE = "leave"


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def find_wake(text: str, phrases: Iterable[str], threshold: float = 0.88) -> str | None:
    """Return the words after the wake phrase, or None if it was not said."""
    spoken = words(text)
    best: tuple[float, int] | None = None
    for phrase in phrases:
        target = words(phrase)
        joined = "".join(target)
        for size in range(max(1, len(target) - 1), len(target) + 2):
            for i in range(len(spoken) - size + 1):
                score = SequenceMatcher(None, "".join(spoken[i : i + size]), joined).ratio()
                if score >= threshold and (best is None or score > best[0]):
                    best = (score, i + size)
    return None if best is None else " ".join(spoken[best[1] :])


def _contains(haystack: list[str], needle: str) -> bool:
    target = needle.split()
    return any(haystack[i : i + len(target)] == target for i in range(len(haystack)))


_START = ("introduce yourself", "introduce", "say hello")
_LEAVE = ("leave", "goodbye", "good bye", "bye", "hang up")
_CORRECT = ("that's wrong", "that is wrong", "wrong")
_CORRECT_FIRST_WORDS = (["change"], ["no"])
_RECAP = ("recap", "what did you get", "what did you hear", "read that back", "read it back")


def parse_command(after_wake: str) -> Command | None:
    """Match the words after the wake phrase with keyword rules.

    Returns None when nothing matches. The caller decides when to fall back to RECAP,
    because with partial prompts the command words may still be arriving.
    """
    spoken = words(after_wake)
    if any(_contains(spoken, k) for k in _START):
        return Command.START
    if any(_contains(spoken, k) for k in _LEAVE):
        return Command.LEAVE
    if spoken[:1] in (["add"], ["note"]):
        return Command.ADD
    if any(_contains(spoken, k) for k in _CORRECT) or spoken[:1] in _CORRECT_FIRST_WORDS:
        return Command.CORRECT
    if any(_contains(spoken, k) for k in _RECAP):
        return Command.RECAP
    return None
