"""Read short spoken answers with keyword rules: yes or no, follow-up outcomes, time zones.

Keyword rules keep answers predictable and fast. When an answer is unclear the caller asks again
rather than guessing.
"""

from enum import StrEnum

from app.domain.commands import contains, words

_YES = (
    "yes",
    "yeah",
    "yep",
    "yup",
    "sure",
    "okay",
    "ok",
    "correct",
    "right",
    "absolutely",
    "definitely",
    "go ahead",
    "of course",
    "that's right",
    "uh huh",
    "it is",
    "i am",
    "speaking",
)
_NO = ("no", "nope", "nah", "not", "don't", "do not", "never", "no thanks", "no thank you")
_UNSURE = ("not sure", "don't know", "do not know", "maybe")
_FILLER = frozenset(
    [
        "yes",
        "yeah",
        "yep",
        "yup",
        "sure",
        "okay",
        "ok",
        "correct",
        "right",
        "please",
        "no",
        "nope",
        "nah",
        "thanks",
        "thank",
        "you",
        "that's",
        "that",
        "is",
        "it",
        "great",
        "fine",
        "good",
        "all",
        "perfect",
    ]
)


def yes_no(text: str) -> bool | None:
    """True for yes, False for no, None when unclear. The first decisive word wins."""
    spoken = words(text)
    if any(contains(spoken, p) for p in _UNSURE):
        return None
    for i in range(len(spoken)):
        rest = spoken[i:]
        if any(contains(rest[: len(p.split())], p) for p in _NO):
            return False
        if any(contains(rest[: len(p.split())], p) for p in _YES):
            return True
    return None


def is_bare_answer(text: str) -> bool:
    """A short yes, no or thanks with nothing else in it, such as "yes, that's right"."""
    spoken = words(text)
    return 0 < len(spoken) <= 5 and all(w in _FILLER for w in spoken)


class Outcome(StrEnum):
    KEPT = "kept"
    PARTIAL = "partial"
    BROKEN = "broken"
    NOT_CHECKED = "not_checked"
    OTHER_DATE = "other_date"
    WRONG_PERSON = "wrong_person"
    STOP = "stop"
    UNCLEAR = "unclear"


_STOP = ("stop calling", "don't call", "do not call", "stop", "remove my number", "unsubscribe")
_WRONG_PERSON = (
    "wrong number",
    "wrong person",
    "who is this",
    "who's this",
    "didn't ask",
    "did not ask",
    "never asked",
    "no idea what",
)
_NOT_NOW = (
    "not now",
    "not a good time",
    "bad time",
    "busy",
    "call me later",
    "call back later",
    "later",
    "driving",
)
_NOT_CHECKED = (
    "haven't checked",
    "have not checked",
    "didn't check",
    "not checked",
    "haven't looked",
    "not looked",
    "let me check",
    "don't know yet",
    "not sure yet",
    *_NOT_NOW,
)
_PARTIAL = (
    "just says",
    "only says",
    "it just said",
    "only said",
    "doesn't say",
    "does not say",
    "didn't say",
    "doesn't mention",
    "does not mention",
    "didn't mention",
    "nothing about",
    "partly",
    "partially",
    "part of it",
    "some of it",
    "half of it",
    "but not",
    "but no",
    "but only",
    "but late",
    "came late",
    "too late",
    "only",
    "one of them",
    "missing",
    "without",
)
_NEW_DATE = (
    "now",
    "moved",
    "changed",
    "instead",
    "pushed",
    "said it will",
    "said it'll",
    "new date",
)
_BROKEN = (
    "no",
    "nope",
    "nothing",
    "nobody",
    "no one",
    "neither",
    "none",
    "not yet",
    "hasn't",
    "has not",
    "didn't",
    "did not",
    "haven't received",
    "never",
    "still waiting",
)
_KEPT = (
    "yes",
    "yeah",
    "yep",
    "it does",
    "it did",
    "arrived",
    "came",
    "got it",
    "received",
    "all good",
    "done",
    "it's there",
    "it is there",
)


def _any(spoken: list[str], phrases: tuple[str, ...]) -> bool:
    return any(contains(spoken, p) for p in phrases)


def classify_outcome(text: str, *, mentions_date: bool = False) -> Outcome:
    """Classify the answer to "Did it happen?".

    `mentions_date` is True when the answer contains a date phrase, so "they said it's now
    Monday" reads as a new date rather than a no.
    """
    spoken = words(text)
    if not spoken:
        return Outcome.UNCLEAR
    if _any(spoken, _STOP) and not _any(spoken, ("don't stop", "stopped by")):
        return Outcome.STOP
    if _any(spoken, _WRONG_PERSON):
        return Outcome.WRONG_PERSON
    if _any(spoken, _NOT_CHECKED):
        return Outcome.NOT_CHECKED
    if _any(spoken, _PARTIAL):
        return Outcome.PARTIAL
    if mentions_date and _any(spoken, _NEW_DATE):
        return Outcome.OTHER_DATE
    if _any(spoken, _BROKEN):
        return Outcome.BROKEN
    if _any(spoken, _KEPT):
        return Outcome.KEPT
    return Outcome.UNCLEAR


def is_not_now(text: str) -> bool:
    return _any(words(text), _NOT_NOW)


def is_stop(text: str) -> bool:
    return classify_outcome(text) is Outcome.STOP


def is_wrong_person(text: str) -> bool:
    return _any(words(text), _WRONG_PERSON)


_ZONES = {
    "eastern": "America/New_York",
    "central": "America/Chicago",
    "mountain": "America/Denver",
    "arizona": "America/Phoenix",
    "pacific": "America/Los_Angeles",
    "alaska": "America/Anchorage",
    "hawaii": "Pacific/Honolulu",
    "atlantic": "America/Halifax",
    "newfoundland": "America/St_Johns",
}


def time_zone_answer(text: str) -> str | None:
    """ "Eastern" -> "America/New_York". None when no zone was named."""
    spoken = words(text)
    for word, zone in _ZONES.items():
        if word in spoken:
            return zone
    return None
