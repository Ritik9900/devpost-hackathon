"""The merge keeps corrections to one field on one promise (F5, AGENTS.md 11)."""

import dataclasses
import itertools
from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain.due_dates import resolve_due
from app.domain.grounding import change_supported, ground
from app.domain.promise import (
    Added,
    DueDate,
    Field,
    FieldChanged,
    Kind,
    MergeResult,
    Promise,
    PromiseDraft,
    Status,
    merge,
)
from tests.fakes import CORRECTION_LINE, REP_LINE, draft, requirement_draft

NY = ZoneInfo("America/New_York")
NOW = datetime(2027, 1, 7, 10, 30, tzinfo=NY)


def run(
    current: list[Promise], drafts: list[PromiseDraft], transcript: str, recent: str
) -> MergeResult:
    counter = itertools.count(1)
    grounded = [g for d in drafts if (g := ground(d, transcript)) is not None]
    return merge(
        current,
        grounded,
        change_allowed=lambda field, old, new: change_supported(field, old, new, recent),
        resolve_due=lambda text: resolve_due(text, NOW),
        new_id=lambda: f"p{next(counter)}",
    )


def first_call() -> MergeResult:
    return run([], [draft(), requirement_draft()], REP_LINE, REP_LINE)


def test_new_promises_are_added_with_resolved_dates() -> None:
    result = first_call()
    assert [type(c) for c in result.changes] == [Added, Added]
    commitment, requirement = result.promises
    assert commitment.kind is Kind.COMMITMENT
    assert commitment.due_at == datetime(2027, 1, 8, 12, 0, tzinfo=NY)
    assert commitment.due_has_time
    assert requirement.kind is Kind.REQUIREMENT
    assert requirement.due_at == datetime(2027, 1, 8, 16, 0, tzinfo=NY)


def test_reference_correction_changes_one_field_on_one_promise() -> None:
    before = first_call().promises
    transcript = f"{REP_LINE}\n{CORRECTION_LINE}"
    # The extractor rewrites the reference and also paraphrases the action, uninvited.
    drafts = [
        draft(
            existing_id="p1", reference="4792", what="a confirmation email about the accessible van"
        ),
        requirement_draft(existing_id="p2", reference="4792"),
    ]
    result = run(list(before), drafts, transcript, CORRECTION_LINE)

    assert len(result.promises) == 2
    commitment = result.promises[0]
    assert commitment.reference == "4792"
    unchanged = dataclasses.replace(commitment, reference="4729")
    assert unchanged == before[0]  # nothing else moved
    assert result.changes[0] == FieldChanged("p1", Field.REFERENCE, was_empty=False)


def test_missing_id_still_updates_the_same_promise() -> None:
    before = first_call().promises
    transcript = f"{REP_LINE}\n{CORRECTION_LINE}"
    result = run(list(before), [draft(reference="4792")], transcript, CORRECTION_LINE)
    assert len(result.promises) == 2
    assert result.promises[0].reference == "4792"


def test_extractor_cannot_erase_or_drop_promises() -> None:
    before = first_call().promises
    result = run(
        list(before), [draft(existing_id="p1", reference=None, due_text=None)], REP_LINE, ""
    )
    assert result.promises == before
    assert result.changes == ()


def test_closed_promises_are_never_changed() -> None:
    before = first_call().promises
    kept = [dataclasses.replace(before[0], status=Status.KEPT), before[1]]
    transcript = f"{REP_LINE}\n{CORRECTION_LINE}"
    result = run(kept, [draft(existing_id="p1", reference="4792")], transcript, CORRECTION_LINE)
    assert result.promises[0].reference == "4729"


def test_filling_an_empty_field_is_recorded_as_filled() -> None:
    first = run([], [draft(reference=None)], REP_LINE, REP_LINE).promises
    result = merge(
        first,
        [draft(existing_id="p1", reference="4729")],
        change_allowed=lambda *_: False,  # filling an empty field needs no permission
        resolve_due=lambda _: DueDate(None),
        new_id=lambda: "unused",
    )
    assert result.promises[0].reference == "4729"
    assert result.changes == (FieldChanged("p1", Field.REFERENCE, was_empty=True),)
