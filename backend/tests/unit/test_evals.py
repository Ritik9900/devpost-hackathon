"""The eval runner and its scoring, checked with a scripted extractor (no LLM, no cost)."""

import json
import re
from collections.abc import Sequence

import pytest

from app.domain.promise import Action, Promise
from app.integrations.llm.base import ExtractionResult
from evals.run import CALLS, run_call, summarise
from evals.scoring import Expected
from tests.fakes import ScriptedExtractor, draft

pytestmark = pytest.mark.anyio

CALL_DATA = json.loads(CALLS.read_text(encoding="utf-8"))["calls"]
BY_ID = {c["id"]: c for c in CALL_DATA}


def test_there_are_twenty_well_formed_calls() -> None:
    assert len(CALL_DATA) == 20
    assert len(BY_ID) == 20
    for call in CALL_DATA:
        for raw in call["expected"]["promises"]:
            expected = Expected.parse(raw)
            assert expected.due is None or re.fullmatch(
                r"\d{4}-\d\d-\d\d(T\d\d:\d\d)?", expected.due
            )
        split = call.get("correct_from")
        assert split is None or 0 < split < len(call["turns"])


async def test_story_call_scores_fully_correct() -> None:
    score = await run_call(ScriptedExtractor(), BY_ID["01-wedding-ride"])
    assert score.fully_correct, score
    assert score.edit_correct is True


async def test_no_promise_call_with_nothing_extracted_is_correct() -> None:
    score = await run_call(
        ScriptedExtractor(respond=lambda *_: ExtractionResult((), False)), BY_ID["04-no-promise"]
    )
    assert score.fully_correct


async def test_invented_promise_is_counted_as_extra() -> None:
    def invent(transcript: str, current: Sequence[Promise]) -> ExtractionResult:
        evidence = "We're open from nine to five on Saturdays"
        return ExtractionResult((draft(evidence=evidence, reference=None, due_text=None),), False)

    score = await run_call(ScriptedExtractor(respond=invent), BY_ID["04-no-promise"])
    assert score.extra == 1
    assert not score.fully_correct


async def test_ungrounded_amount_never_reaches_the_score() -> None:
    def wrong_amount(transcript: str, current: Sequence[Promise]) -> ExtractionResult:
        return ExtractionResult(
            (
                draft(
                    action=Action.REFUND,
                    what="a refund",
                    evidence=(
                        "We'll refund forty two dollars and fifty cents to your card by Friday"
                    ),
                    amount_minor=9900,  # not said: grounding blanks it
                    currency="USD",
                    due_text="by Friday",
                    reference=None,
                    success_test=None,
                    expected_detail=None,
                ),
            ),
            False,
        )

    score = await run_call(ScriptedExtractor(respond=wrong_amount), BY_ID["02-single-refund"])
    (promise,) = score.promises
    assert "amount None != 4250" in promise.mismatches


async def test_summary_counts() -> None:
    scores = [
        await run_call(ScriptedExtractor(), BY_ID["01-wedding-ride"]),
        await run_call(
            ScriptedExtractor(respond=lambda *_: ExtractionResult((), False)),
            BY_ID["04-no-promise"],
        ),
    ]
    summary = summarise(scores)
    assert summary["calls_fully_correct"] == 2
    assert summary["commitments_captured_correctly"] == "3/3"
    assert summary["single_item_edits_correct"] == "1/1"
