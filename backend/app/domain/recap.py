"""Recaps and correction read-backs, built from templates (AGENTS.md 4.2, 4.4, F4 and F5).

No LLM writes speech, so recaps are predictable, fast and testable. A recap stays under about
twenty seconds of speech; promises not yet read back go first, and the rest wait for the next recap.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import tzinfo
from enum import StrEnum

from app.domain import scripts
from app.domain.numbers import cardinal, digits_spoken
from app.domain.promise import (
    Added,
    Certainty,
    Change,
    Field,
    Kind,
    Party,
    Promise,
    Status,
)
from app.domain.speech import estimate_seconds, spoken_due, spoken_money

MAX_RECAP_SECONDS = 20.0
MAX_CHANGES_READ = 3
CALL_WIDE = "*"  # reference and representative's name are asked once per call, not per promise

_KIND_ORDER = {Kind.COMMITMENT: 0, Kind.REQUIREMENT: 1, Kind.ACCEPTED_TASK: 2}
_UNSPOKEN_FIELDS = frozenset({Field.SUCCESS_TEST, Field.EXPECTED_DETAIL})


class Detail(StrEnum):
    PARTY = "party"
    DUE = "due"
    REFERENCE = "reference"
    REP_NAME = "rep_name"


AskedKey = tuple[str, Detail]


@dataclass(frozen=True, slots=True)
class Question:
    key: AskedKey
    text: str


@dataclass(frozen=True, slots=True)
class Recap:
    text: str
    read_ids: tuple[str, ...]
    question: Question | None


def due_phrase(promise: Promise, zone: tzinfo) -> str | None:
    """ "by noon on Friday the eighth of January", or the words as said if unresolved."""
    if promise.due_at is not None:
        local = promise.due_at.astimezone(zone)
        return f"by {spoken_due(local, has_time=promise.due_has_time)}"
    return promise.due_text


def subject(promise: Promise) -> str:
    """The promise phrased to follow "I heard"."""
    what = promise.what
    if promise.amount_minor is not None:
        what += f" of {spoken_money(promise.amount_minor, promise.currency)}"
    if promise.conditions:
        what += f", {promise.conditions}"
    if promise.kind is Kind.REQUIREMENT:
        return f"you need to {what}"
    if promise.kind is Kind.ACCEPTED_TASK:
        return f"you'll {what}"
    return what


def sentence(promise: Promise, zone: tzinfo) -> str:
    return scripts.recap_line(
        subject(promise),
        due_phrase(promise, zone),
        hedged=promise.certainty is Certainty.HEDGED,
    )


def compose_recap(
    promises: Sequence[Promise],
    *,
    zone: tzinfo,
    asked: frozenset[AskedKey],
    max_seconds: float = MAX_RECAP_SECONDS,
) -> Recap | None:
    """The recap to speak, or None when nothing has been heard yet."""
    open_promises = [p for p in promises if p.is_open]
    if not open_promises:
        return None
    ordered = sorted(
        open_promises,
        key=lambda p: (p.status is not Status.HEARD, _KIND_ORDER[p.kind], p.party is Party.UNCLEAR),
    )
    references = {p.reference for p in open_promises if p.reference}
    shared_reference = references.pop() if len(references) == 1 else None

    sentences: list[str] = []
    read: list[Promise] = []
    for promise in ordered:
        line = sentence(promise, zone)
        if promise.reference and shared_reference is None:
            line += " " + scripts.reference_line(digits_spoken(promise.reference))
        if read and estimate_seconds(" ".join([*sentences, line])) > max_seconds:
            break
        sentences.append(line)
        read.append(promise)
    if shared_reference is not None:
        sentences.append(scripts.reference_line(digits_spoken(shared_reference)))

    remaining = len(ordered) - len(read)
    question = None
    if remaining:
        sentences.append(scripts.more_items(cardinal(remaining), remaining))
    else:
        question = next_question(read, open_promises, asked)
        if question is not None:
            sentences.append(question.text)
    return Recap(" ".join(sentences), tuple(p.id for p in read), question)


def next_question(
    included: Sequence[Promise], everything: Sequence[Promise], asked: frozenset[AskedKey]
) -> Question | None:
    """At most one missing detail per recap: party, then due date, reference, rep's name."""
    for promise in included:
        key = (promise.id, Detail.PARTY)
        if promise.party is Party.UNCLEAR and key not in asked:
            return Question(key, scripts.ASK_PARTY)
    for promise in included:
        key = (promise.id, Detail.DUE)
        if promise.due_at is None and key not in asked:
            text = scripts.ask_due_date(promise.due_text) if promise.due_text else scripts.ASK_DUE
            return Question(key, text)
    if not any(p.reference for p in everything) and (CALL_WIDE, Detail.REFERENCE) not in asked:
        return Question((CALL_WIDE, Detail.REFERENCE), scripts.ASK_REFERENCE)
    if not any(p.rep_first_name for p in everything) and (CALL_WIDE, Detail.REP_NAME) not in asked:
        return Question((CALL_WIDE, Detail.REP_NAME), scripts.ASK_REP_NAME)
    return None


def _field_value(promise: Promise, field: Field, zone: tzinfo) -> str | None:
    if field is Field.REFERENCE and promise.reference:
        return digits_spoken(promise.reference)
    if field is Field.AMOUNT and promise.amount_minor is not None:
        return spoken_money(promise.amount_minor, promise.currency)
    if field is Field.DUE:
        if promise.due_at is not None:
            return spoken_due(promise.due_at.astimezone(zone), has_time=promise.due_has_time)
        return promise.due_text
    if field is Field.PARTY:
        return {Party.COMPANY: "the company", Party.USER: "you"}.get(promise.party)
    values = {
        Field.REP_NAME: promise.rep_first_name,
        Field.CONDITIONS: promise.conditions,
        Field.COMPANY: promise.company,
    }
    return values.get(field)


def compose_changes(
    changes: Sequence[Change], promises: Sequence[Promise], *, zone: tzinfo
) -> str | None:
    """Read back only what changed: "Changed. The reference is four seven nine two."

    A detail shared by several promises, such as the call's reference, is read once.
    """
    by_id = {p.id: p for p in promises}
    lines: list[str] = []
    for change in changes:
        promise = by_id.get(change.promise_id)
        line = _change_line(change, promise, zone) if promise else None
        if line and line not in lines:
            lines.append(line)
        if len(lines) == MAX_CHANGES_READ:
            break
    return " ".join(lines) or None


def _change_line(change: Change, promise: Promise, zone: tzinfo) -> str | None:
    if isinstance(change, Added):
        return scripts.added(sentence(promise, zone))
    if change.field in _UNSPOKEN_FIELDS:
        return None
    if change.field is Field.WHAT:
        return scripts.changed_action(subject(promise))
    value = _field_value(promise, change.field, zone)
    if value is None:
        return None
    template = scripts.noted if change.was_empty else scripts.changed
    return template(change.field.value, value)


def chase_facts(promise: Promise, *, call_day: str, zone: tzinfo) -> str:
    """The details for the user's next call, with the reference spelled slowly."""
    reference = digits_spoken(promise.reference, slow=True) if promise.reference else None
    return scripts.chase_facts(call_day, subject(promise), due_phrase(promise, zone), reference)


def cutoff(requirement: Promise | None, zone: tzinfo) -> str | None:
    """The customer's deadline: "I heard you need to reply yes, by four ... on Friday ..."."""
    if requirement is None:
        return None
    phrase = due_phrase(requirement, zone)
    if phrase is None:
        return None
    what = requirement.what + (f", {requirement.conditions}" if requirement.conditions else "")
    return scripts.cutoff_line(what, phrase)
