"""Score extracted promises against a scripted call's expectations (AGENTS.md 11 metrics).

A promise is captured correctly when party, kind, action, amount, reference, due date and
conditions all match. A value the script did not expect counts as an unexpected detail.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import tzinfo
from typing import Any

from app.domain.promise import Promise


@dataclass(frozen=True, slots=True)
class Expected:
    party: str
    kinds: tuple[str, ...]
    actions: tuple[str, ...]
    due: str | None
    reference: str | None
    amount_minor: int | None
    conditions: tuple[str, ...] | None
    certainty: str | None = None
    rep_first_name: str | None = None
    what_contains: tuple[str, ...] = ()

    @classmethod
    def parse(cls, raw: dict[str, Any]) -> "Expected":
        def many(value: Any) -> tuple[str, ...]:
            return tuple(value) if isinstance(value, list) else (value,)

        return cls(
            party=raw["party"],
            kinds=many(raw["kind"]),
            actions=many(raw["action"]),
            due=raw.get("due"),
            reference=raw.get("reference"),
            amount_minor=raw.get("amount_minor"),
            conditions=tuple(raw["conditions"]) if raw.get("conditions") else None,
            certainty=raw.get("certainty"),
            rep_first_name=raw.get("rep_first_name"),
            what_contains=tuple(raw.get("what_contains", ())),
        )


@dataclass
class PromiseScore:
    expected: Expected
    matched: bool
    mismatches: list[str] = field(default_factory=list)

    @property
    def correct(self) -> bool:
        return self.matched and not self.mismatches


@dataclass
class CallScore:
    call_id: str
    promises: list[PromiseScore]
    extra: int  # produced promises the script did not expect
    unexpected_details: list[str]
    objection_correct: bool
    edit_correct: bool | None  # None when the call has no correction
    error: str | None = None

    @property
    def fully_correct(self) -> bool:
        return (
            self.error is None
            and all(p.correct for p in self.promises)
            and self.extra == 0
            and self.objection_correct
            and self.edit_correct is not False
        )


def _due(promise: Promise, zone: tzinfo) -> str | None:
    if promise.due_at is None:
        return None
    local = promise.due_at.astimezone(zone)
    return local.strftime("%Y-%m-%dT%H:%M") if promise.due_has_time else local.strftime("%Y-%m-%d")


def _reference(value: str | None) -> str | None:
    return "".join(ch for ch in value if ch.isalnum()).upper() if value else None


def _compare(expected: Expected, promise: Promise, zone: tzinfo) -> list[str]:
    problems: list[str] = []
    if promise.action.value not in expected.actions:
        problems.append(f"action {promise.action.value}")
    if _due(promise, zone) != expected.due:
        problems.append(f"due {_due(promise, zone)} != {expected.due}")
    if _reference(promise.reference) != _reference(expected.reference):
        problems.append(f"reference {promise.reference} != {expected.reference}")
    if promise.amount_minor != expected.amount_minor:
        problems.append(f"amount {promise.amount_minor} != {expected.amount_minor}")
    conditions = (promise.conditions or "").lower()
    if expected.conditions is None and promise.conditions:
        problems.append("unexpected conditions")
    if expected.conditions and not all(word in conditions for word in expected.conditions):
        problems.append("conditions missing")
    if expected.certainty and promise.certainty.value != expected.certainty:
        problems.append(f"certainty {promise.certainty.value}")
    if expected.rep_first_name and promise.rep_first_name != expected.rep_first_name:
        problems.append(f"rep name {promise.rep_first_name}")
    what = promise.what.lower()
    if expected.what_contains and not all(word in what for word in expected.what_contains):
        problems.append("action wording")
    return problems


def _candidates(expected: Expected, promises: Sequence[Promise], used: set[str]) -> list[Promise]:
    return [
        p
        for p in promises
        if p.id not in used and p.party.value == expected.party and p.kind.value in expected.kinds
    ]


def score_promises(
    expected: Sequence[Expected], produced: Sequence[Promise], zone: tzinfo
) -> tuple[list[PromiseScore], int, list[str]]:
    """Pair each expected promise with its best produced match."""
    used: set[str] = set()
    scores: list[PromiseScore] = []
    for item in expected:
        options = _candidates(item, produced, used)
        if not options:
            scores.append(PromiseScore(item, matched=False, mismatches=["not captured"]))
            continue
        best = min(options, key=lambda p: len(_compare(item, p, zone)))
        used.add(best.id)
        scores.append(PromiseScore(item, matched=True, mismatches=_compare(item, best, zone)))

    extras = [p for p in produced if p.id not in used]
    unexpected = [
        f"extra promise with {name}"
        for p in extras
        for name, value in (
            ("amount", p.amount_minor),
            ("reference", p.reference),
            ("due", p.due_at),
        )
        if value is not None
    ]
    for score in scores:
        for problem in score.mismatches:
            if problem.startswith(("amount", "reference")) and "!= None" in problem:
                unexpected.append(problem)
    return scores, len(extras), unexpected


def edit_is_single(before: Sequence[Promise], after: Sequence[Promise]) -> bool:
    """The correction changed exactly one kind of field and left the promise count alone."""
    if len(before) != len(after):
        return False
    by_id = {p.id: p for p in before}
    changed_fields: set[str] = set()
    for promise in after:
        old = by_id.get(promise.id)
        if old is None:
            return False
        for name in ("what", "amount_minor", "due_at", "reference", "conditions", "party", "kind"):
            if getattr(old, name) != getattr(promise, name):
                changed_fields.add(name)
    return len(changed_fields) == 1
