"""Promises: what each side said it will do (AGENTS.md 8.2 and 9)."""

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from enum import StrEnum


class Party(StrEnum):
    COMPANY = "company"
    USER = "user"
    UNCLEAR = "unclear"


class Kind(StrEnum):
    COMMITMENT = "commitment"
    REQUIREMENT = "requirement"
    ACCEPTED_TASK = "accepted_task"


class Action(StrEnum):
    REFUND = "refund"
    PAYMENT = "payment"
    CALLBACK = "callback"
    VISIT = "visit"
    DELIVERY = "delivery"
    DOCUMENT = "document"
    FIX = "fix"
    OTHER = "other"


class Certainty(StrEnum):
    FIRM = "firm"
    HEDGED = "hedged"


class Status(StrEnum):
    HEARD = "heard"
    READ_BACK = "read_back"
    DUE = "due"
    KEPT = "kept"
    PARTIAL = "partial"
    BROKEN = "broken"
    CANCELLED = "cancelled"
    UNREACHED = "unreached"


OUTCOMES = frozenset({Status.KEPT, Status.PARTIAL, Status.BROKEN})
CLOSED = OUTCOMES | {Status.CANCELLED, Status.UNREACHED}


class Field(StrEnum):
    """Fields a correction can change. Values are the spoken names."""

    WHAT = "action"
    AMOUNT = "amount"
    DUE = "due date"
    REFERENCE = "reference"
    REP_NAME = "representative's name"
    CONDITIONS = "condition"
    COMPANY = "company"
    PARTY = "responsible party"
    SUCCESS_TEST = "check"
    EXPECTED_DETAIL = "expected detail"


@dataclass(frozen=True, slots=True)
class Promise:
    id: str
    party: Party
    kind: Kind
    action: Action
    what: str
    certainty: Certainty = Certainty.FIRM
    company: str | None = None
    success_test: str | None = None
    expected_detail: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    due_text: str | None = None
    due_at: datetime | None = None  # timezone-aware, UTC when stored
    due_has_time: bool = False
    reference: str | None = None
    rep_first_name: str | None = None
    conditions: str | None = None
    status: Status = Status.HEARD
    replaces_id: str | None = None

    @property
    def is_open(self) -> bool:
        return self.status not in CLOSED

    @property
    def is_company_commitment(self) -> bool:
        return self.party is Party.COMPANY and self.kind is Kind.COMMITMENT


@dataclass(frozen=True, slots=True)
class PromiseDraft:
    """One promise as the extractor returned it, before grounding and merging."""

    existing_id: str | None
    replaces_id: str | None
    company: str | None
    party: Party
    kind: Kind
    action: Action
    what: str
    success_test: str | None
    expected_detail: str | None
    amount_minor: int | None
    currency: str | None
    due_text: str | None
    reference: str | None
    rep_first_name: str | None
    conditions: str | None
    evidence: str
    certainty: Certainty


@dataclass(frozen=True, slots=True)
class DueDate:
    """A resolved due date. `at` is timezone-aware, or None when it was missing or ambiguous."""

    at: datetime | None
    has_time: bool = False
    ambiguous: bool = False


@dataclass(frozen=True, slots=True)
class FieldChanged:
    promise_id: str
    field: Field
    was_empty: bool


@dataclass(frozen=True, slots=True)
class Added:
    promise_id: str


Change = FieldChanged | Added


@dataclass(frozen=True, slots=True)
class MergeResult:
    promises: tuple[Promise, ...]
    changes: tuple[Change, ...]


# Extraction starts at once when a final prompt contains one of these (AGENTS.md 8.1).
EXTRACTION_CUES = (
    "refund",
    "by noon",
    "we'll send",
    "we will send",
    "we'll email",
    "we will email",
    "we'll call",
    "we will call",
    "reply by",
    "within",
    "reference",
    "business days",
    "by tomorrow",
    "by the end",
)


def has_cue(text: str) -> bool:
    lowered = text.lower()
    return any(cue in lowered for cue in EXTRACTION_CUES)


_DRAFT_FIELDS: dict[Field, str] = {
    Field.WHAT: "what",
    Field.AMOUNT: "amount_minor",
    Field.DUE: "due_text",
    Field.REFERENCE: "reference",
    Field.REP_NAME: "rep_first_name",
    Field.CONDITIONS: "conditions",
    Field.COMPANY: "company",
    Field.PARTY: "party",
    Field.SUCCESS_TEST: "success_test",
    Field.EXPECTED_DETAIL: "expected_detail",
}

ChangeAllowed = Callable[[Field, object, object], bool]
ResolveDue = Callable[[str], DueDate]


def merge(
    current: Sequence[Promise],
    drafts: Sequence[PromiseDraft],
    *,
    change_allowed: ChangeAllowed,
    resolve_due: ResolveDue,
    new_id: Callable[[], str],
) -> MergeResult:
    """Apply extractor output to the current promises.

    - A draft naming an existing promise (or one it replaces) updates that promise in place, so a
      corrected reference leaves one promise.
    - A field the draft leaves empty keeps its value: the extractor cannot erase facts.
    - `change_allowed(field, old, new)` decides whether a filled field may change; the caller
      checks the new value against what was said since the last extraction.
    - Closed promises are never changed, and promises the draft list omits are kept.
    """
    promises = {p.id: p for p in current}
    order = [p.id for p in current]
    changes: list[Change] = []

    for draft in drafts:
        target = _target(promises, draft)
        if target is None:
            promise = _new_promise(draft, new_id(), resolve_due)
            promises[promise.id] = promise
            order.append(promise.id)
            changes.append(Added(promise.id))
            continue
        if not target.is_open:
            continue
        updated, changed = _apply(target, draft, change_allowed, resolve_due)
        promises[target.id] = updated
        changes.extend(changed)

    return MergeResult(tuple(promises[i] for i in order), tuple(changes))


def _target(promises: dict[str, Promise], draft: PromiseDraft) -> Promise | None:
    for key in (draft.existing_id, draft.replaces_id):
        if key and key in promises:
            return promises[key]
    # The extractor sometimes forgets the id. Treat a near-identical promise as the same one.
    for promise in promises.values():
        if _same_promise(promise, draft):
            return promise
    return None


def _same_promise(promise: Promise, draft: PromiseDraft) -> bool:
    if (promise.kind, promise.action, promise.party) != (draft.kind, draft.action, draft.party):
        return False
    if promise.due_text and promise.due_text == draft.due_text:
        return True
    if promise.reference and promise.reference == draft.reference:
        return True
    return SequenceMatcher(None, promise.what.lower(), draft.what.lower()).ratio() >= 0.8


def _new_promise(draft: PromiseDraft, promise_id: str, resolve_due: ResolveDue) -> Promise:
    due = resolve_due(draft.due_text) if draft.due_text else DueDate(None)
    return Promise(
        id=promise_id,
        party=draft.party,
        kind=draft.kind,
        action=draft.action,
        what=draft.what,
        certainty=draft.certainty,
        company=draft.company,
        success_test=draft.success_test,
        expected_detail=draft.expected_detail,
        amount_minor=draft.amount_minor,
        currency=draft.currency if draft.amount_minor is not None else None,
        due_text=draft.due_text,
        due_at=due.at,
        due_has_time=due.has_time,
        reference=draft.reference,
        rep_first_name=draft.rep_first_name,
        conditions=draft.conditions,
    )


def _apply(
    promise: Promise,
    draft: PromiseDraft,
    change_allowed: ChangeAllowed,
    resolve_due: ResolveDue,
) -> tuple[Promise, list[FieldChanged]]:
    updates: dict[str, object] = {}
    changed: list[FieldChanged] = []
    for field, name in _DRAFT_FIELDS.items():
        old = getattr(promise, name)
        new = getattr(draft, name)
        if new is None or new == old:
            continue
        if field is Field.PARTY and new is Party.UNCLEAR:
            continue  # never make a promise less specific
        if old is not None and old is not Party.UNCLEAR and not change_allowed(field, old, new):
            continue
        updates[name] = new
        changed.append(FieldChanged(promise.id, field, was_empty=old is None))

    if "amount_minor" in updates:
        updates["currency"] = draft.currency
    if "due_text" in updates:
        due = resolve_due(str(updates["due_text"]))
        updates["due_at"] = due.at
        updates["due_has_time"] = due.has_time
    return dataclasses.replace(promise, **updates), changed
