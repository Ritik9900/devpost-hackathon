"""Run the 20 scripted calls through the configured LLM: `uv run python -m evals.run`.

Each call goes through the same redaction, grounding, date resolution and merge as a live call.
This spends money on the LLM provider, so it is run by hand, not in CI. Results are printed and
written to evals/results/latest.json. Publish what it measures, including misses.
"""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.config import Settings
from app.domain.promise import Promise
from app.domain.redact import redact
from app.integrations.llm.base import ExtractionError, Extractor
from app.integrations.llm.factory import build_extractor
from app.services.extraction import apply_extraction
from evals.scoring import CallScore, Expected, edit_is_single, score_promises

HERE = Path(__file__).resolve().parent
CALLS = HERE / "calls.json"
RESULTS = HERE / "results" / "latest.json"


async def _extract(
    extractor: Extractor,
    turns: list[str],
    current: tuple[Promise, ...],
    *,
    recent_from: int,
    zone: ZoneInfo,
    now: datetime,
) -> tuple[tuple[Promise, ...], bool]:
    transcript = "\n".join(turns)
    result = await extractor.extract(transcript, current)
    applied = apply_extraction(
        current,
        result.drafts,
        transcript=transcript,
        recent="\n".join(turns[recent_from:]),
        zone=zone,
        now=now,
    )
    return applied.merged.promises, result.objection


async def run_call(extractor: Extractor, call: dict[str, Any]) -> CallScore:
    zone = ZoneInfo(call["zone"])
    now = datetime.fromisoformat(call["call_time"]).astimezone(UTC)
    turns = [redact(t) for t in call["turns"]]
    expected = [Expected.parse(p) for p in call["expected"]["promises"]]
    split = call.get("correct_from")
    try:
        before: tuple[Promise, ...] = ()
        if split is not None:
            before, _ = await _extract(
                extractor, turns[:split], (), recent_from=0, zone=zone, now=now
            )
        produced, objection = await _extract(
            extractor, turns, before, recent_from=split or 0, zone=zone, now=now
        )
    except ExtractionError as error:
        return CallScore(call["id"], [], 0, [], False, None, error=str(error))
    promises, extra, unexpected = score_promises(expected, produced, zone)
    edit = edit_is_single(before, produced) if split is not None else None
    return CallScore(
        call_id=call["id"],
        promises=promises,
        extra=extra,
        unexpected_details=unexpected,
        objection_correct=objection == call["expected"]["objection"],
        edit_correct=edit,
    )


def summarise(scores: list[CallScore]) -> dict[str, Any]:
    promise_scores = [p for s in scores for p in s.promises]
    no_promise_calls = [s for s in scores if not s.promises]
    captured = sum(p.correct for p in promise_scores) + sum(
        s.extra == 0 and s.error is None for s in no_promise_calls
    )
    edits = [s.edit_correct for s in scores if s.edit_correct is not None]
    total = len(promise_scores) + len(no_promise_calls)
    return {
        "calls": len(scores),
        "calls_fully_correct": sum(s.fully_correct for s in scores),
        "commitments_captured_correctly": f"{captured}/{total}",
        "unexpected_details": sum(len(s.unexpected_details) for s in scores),
        "extra_promises": sum(s.extra for s in scores),
        "single_item_edits_correct": f"{sum(edits)}/{len(edits)}",
        "objections_correct": sum(s.objection_correct for s in scores),
        "errors": sum(s.error is not None for s in scores),
    }


async def main(only: str | None) -> int:
    settings = Settings()
    extractor = build_extractor(settings)
    if extractor is None:
        print("Set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY to run the evals.", file=sys.stderr)
        return 2
    calls = json.loads(CALLS.read_text(encoding="utf-8"))["calls"]
    if only:
        calls = [c for c in calls if c["id"].startswith(only)]
    try:
        scores = [await run_call(extractor, call) for call in calls]
    finally:
        await extractor.aclose()

    for score in scores:
        mark = "PASS" if score.fully_correct else "MISS"
        problems = [m for p in score.promises for m in p.mismatches]
        if score.extra:
            problems.append(f"{score.extra} extra promise(s)")
        if not score.objection_correct:
            problems.append("objection wrong")
        if score.edit_correct is False:
            problems.append("edit changed more than one field")
        if score.error:
            problems.append(f"error {score.error}")
        print(f"{mark}  {score.call_id:<28} {'; '.join(problems)}")

    summary = summarise(scores)
    print(json.dumps(summary, indent=2))
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(
        json.dumps(
            {
                "model": settings.llm_model,
                "ran_at": datetime.now(UTC).isoformat(),
                "summary": summary,
                "calls": [asdict(s) for s in scores],
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    return 0


def cli() -> None:
    parser = argparse.ArgumentParser(description="Run the scripted calls through the real LLM.")
    parser.add_argument("--only", help="run only calls whose id starts with this")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.only)))


if __name__ == "__main__":
    cli()
