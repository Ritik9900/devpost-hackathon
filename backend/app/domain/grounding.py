"""Grounding: every detail must appear in what was said (product rule 5, AGENTS.md 8.3).

The extractor's output is checked against the transcript. A promise whose evidence is not in the
transcript is rejected; an amount, reference, date phrase or name that is not there is blanked.
"""

import dataclasses
import re
from difflib import SequenceMatcher

from app.domain.numbers import spoken_numbers
from app.domain.promise import Field, PromiseDraft

_NON_WORD = re.compile(r"[^a-z0-9]+")
_FUZZY_RATIO = 0.88

_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "to",
        "of",
        "for",
        "and",
        "or",
        "by",
        "on",
        "in",
        "at",
        "is",
        "are",
        "was",
        "be",
        "will",
        "you",
        "your",
        "we",
        "our",
        "it",
        "its",
        "that",
        "this",
        "with",
        "from",
        "as",
        "have",
        "has",
        "i",
        "me",
        "my",
        "they",
        "them",
        "their",
    ]
)


def normalise(text: str) -> str:
    return _NON_WORD.sub(" ", text.lower()).strip()


def phrase_in(phrase: str, transcript: str) -> bool:
    """True when the phrase is in the transcript, ignoring case and punctuation.

    A close fuzzy match also counts, because the extractor may change a word when it quotes.
    """
    needle = normalise(phrase)
    if not needle:
        return False
    haystack = normalise(transcript)
    if f" {needle} " in f" {haystack} ":
        return True
    target = needle.split()
    words = haystack.split()
    size = len(target)
    if size < 3 or size > len(words):
        return False
    return any(
        SequenceMatcher(None, " ".join(words[i : i + size]), needle).ratio() >= _FUZZY_RATIO
        for i in range(len(words) - size + 1)
    )


def amount_in(amount_minor: int, transcript: str) -> bool:
    numbers = spoken_numbers(transcript)
    major, minor = divmod(amount_minor, 100)
    if minor == 0:
        return str(major) in numbers
    return f"{major}.{minor:02d}" in numbers or (str(major) in numbers and str(minor) in numbers)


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


def _spelled(transcript: str) -> str:
    """Letters and digits only, with digit words as digits: "K L seven seven" -> "kl77"."""
    tokens = re.findall(r"[a-z]+|\d", transcript.lower())
    return "".join(_DIGIT_WORDS.get(token, token) for token in tokens)


def reference_in(reference: str, transcript: str) -> bool:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", reference).lower()
    if not cleaned:
        return False
    if cleaned.isdigit() and cleaned in spoken_numbers(transcript):
        return True
    return cleaned in _spelled(transcript) or cleaned in re.sub(
        r"[^a-z0-9]", "", transcript.lower()
    )


def name_in(name: str, transcript: str) -> bool:
    return normalise(name) in normalise(transcript).split()


def _digits_grounded(text: str | None, transcript: str) -> bool:
    if not text:
        return True
    heard = spoken_numbers(transcript)
    return all(number in heard for number in re.findall(r"\d+", text))


def ground(draft: PromiseDraft, transcript: str) -> PromiseDraft | None:
    """Return the draft with unsupported details blanked, or None to reject it."""
    if not draft.evidence or not phrase_in(draft.evidence, transcript):
        return None
    if not _digits_grounded(draft.what, transcript):
        return None

    amount = draft.amount_minor
    if amount is not None and (amount < 0 or not amount_in(amount, transcript)):
        amount = None
    currency = draft.currency.upper() if draft.currency and amount is not None else None
    if currency is not None and not re.fullmatch(r"[A-Z]{3}", currency):
        currency = None

    reference = draft.reference
    if reference and not reference_in(reference, transcript):
        reference = None
    due_text = draft.due_text
    if due_text and not phrase_in(due_text, transcript):
        due_text = None
    rep_first_name = draft.rep_first_name
    if rep_first_name and not name_in(rep_first_name, transcript):
        rep_first_name = None

    def digits_checked(text: str | None) -> str | None:
        return text if _digits_grounded(text, transcript) else None

    return dataclasses.replace(
        draft,
        amount_minor=amount,
        currency=currency,
        reference=reference,
        due_text=due_text,
        rep_first_name=rep_first_name,
        conditions=digits_checked(draft.conditions),
        success_test=digits_checked(draft.success_test),
        expected_detail=digits_checked(draft.expected_detail),
    )


def _content_words(text: str) -> set[str]:
    return {w for w in normalise(text).split() if w not in _STOPWORDS}


def change_supported(field: Field, old: object, new: object, recent: str) -> bool:
    """May a filled field change? Only if the new value is in what was said since last time.

    This stops the extractor rephrasing or reshuffling fields that nobody corrected, so a
    corrected reference changes that one field.
    """
    if not recent.strip():
        return False
    if field is Field.REFERENCE:
        return reference_in(str(new), recent)
    if field is Field.AMOUNT and isinstance(new, int):
        return amount_in(new, recent)
    if field is Field.REP_NAME:
        return name_in(str(new), recent)
    if field is Field.DUE:
        return phrase_in(str(new), recent)
    if field is Field.PARTY:
        return False  # only an unclear party may be filled in
    added = _content_words(str(new)) - _content_words(str(old))
    if not added:
        return False
    recent_words = _content_words(recent)
    return len(added & recent_words) * 2 >= len(added)
