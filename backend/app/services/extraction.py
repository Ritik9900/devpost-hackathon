"""Background promise extraction during a call (AGENTS.md 8.1).

1. Final prompts arrive already redacted, and are kept in memory for ten minutes only.
2. Extraction starts 1.5 seconds after the last final prompt, or at once for a cue such as "refund".
   One extraction runs at a time; a request during a run schedules one more run.
3. The extractor returns the full list. Grounding, due-date resolution and the merge happen here,
   then the promises are saved and the session is told.

The transcript is never stored or logged, and it is dropped when the session ends (product rule 7).
"""

import asyncio
import contextlib
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo

from app.db.database import Database
from app.domain.due_dates import resolve_due
from app.domain.grounding import change_supported, ground
from app.domain.promise import (
    Added,
    Change,
    DueDate,
    Field,
    FieldChanged,
    MergeResult,
    Promise,
    PromiseDraft,
    merge,
)
from app.domain.scheduling import zone_of
from app.domain.session import NotesFailed, NotesUpdated
from app.integrations.llm.base import ExtractionError, Extractor
from app.observability.log import log_event, now_ms
from app.services.clock import Monotonic, WallClock, monotonic, utc_now

DEBOUNCE_SECONDS = 1.5
WINDOW_SECONDS = 600.0

NotesCallback = Callable[[NotesUpdated | NotesFailed], Awaitable[None]]
ObjectionCallback = Callable[[], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class _Turn:
    seq: int
    at: float
    text: str


@dataclass(frozen=True, slots=True)
class AppliedExtraction:
    merged: MergeResult
    rejected: int  # drafts dropped by the grounding check


def apply_extraction(
    current: Sequence[Promise],
    drafts: Sequence[PromiseDraft],
    *,
    transcript: str,
    recent: str,
    zone: tzinfo | None,
    now: datetime,
    new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
) -> AppliedExtraction:
    """Ground the extractor's drafts, resolve due dates and merge them into the current promises.

    `recent` is what was said since the last extraction: only it may change a filled field.
    Without a time zone no date is resolved, so the agent asks first.
    """
    grounded = [g for d in drafts if (g := ground(d, transcript)) is not None]

    def resolve(text: str) -> DueDate:
        if zone is None:
            return DueDate(None, ambiguous=True)
        return resolve_due(text, now.astimezone(zone))

    def allowed(field: Field, old: object, new: object) -> bool:
        return change_supported(field, old, new, recent)

    merged = merge(current, grounded, change_allowed=allowed, resolve_due=resolve, new_id=new_id)
    return AppliedExtraction(merged, len(drafts) - len(grounded))


class PromiseStore:
    """Saves one session's promises and records each change as an event, without its value."""

    def __init__(self, db: Database, *, session_id: str, user_id: str) -> None:
        self._db = db
        self._session_id = session_id
        self._user_id = user_id

    async def save(self, promises: Sequence[Promise], changes: Sequence[Change]) -> None:
        async with self._db.unit() as repo:
            await repo.promises.save_all(
                session_id=self._session_id, user_id=self._user_id, promises=promises
            )
            for change in changes:
                if isinstance(change, Added):
                    await repo.promises.add_event(change.promise_id, "added", {"source": "heard"})
                elif isinstance(change, FieldChanged):
                    kind = "filled" if change.was_empty else "corrected"
                    data = {"field": change.field.name.lower(), "source": "heard"}
                    await repo.promises.add_event(change.promise_id, kind, data)

    async def delete_all(self) -> None:
        async with self._db.unit() as repo:
            ids = [p.id for p in await repo.promises.list_for_session(self._session_id)]
            await repo.jobs.cancel_scheduled(ids)
            await repo.promises.delete_for_session(self._session_id)


class ExtractionPipeline:
    def __init__(
        self,
        *,
        extractor: Extractor | None,
        store: PromiseStore,
        on_notes: NotesCallback,
        on_objection: ObjectionCallback,
        zone_name: str | None,
        session_id: str,
        initial: Sequence[Promise] = (),
        clock: WallClock = utc_now,
        ticks: Monotonic = monotonic,
        debounce_seconds: float = DEBOUNCE_SECONDS,
        window_seconds: float = WINDOW_SECONDS,
    ) -> None:
        self._extractor = extractor
        self._store = store
        self._on_notes = on_notes
        self._on_objection = on_objection
        self._zone = zone_of(zone_name)
        self._session_id = session_id
        self._promises: tuple[Promise, ...] = tuple(initial)
        self._clock = clock
        self._ticks = ticks
        self._debounce_seconds = debounce_seconds
        self._window_seconds = window_seconds
        self._turns: list[_Turn] = []
        self._extracted_seq = 0
        self._task: asyncio.Task[None] | None = None
        self._debounce: asyncio.Task[None] | None = None
        self._rerun = False
        self._stopped = False

    @property
    def busy(self) -> bool:
        """An extraction is running or waiting out its debounce."""
        return any(task is not None and not task.done() for task in (self._task, self._debounce))

    def set_zone(self, zone_name: str) -> None:
        self._zone = zone_of(zone_name)

    def add(self, seq: int, text: str) -> None:
        if not self._stopped:
            self._turns.append(_Turn(seq, self._ticks(), text))

    def request(self, *, urgent: bool) -> None:
        if self._stopped:
            return
        if self._task is not None and not self._task.done():
            self._rerun = True
            return
        if urgent:
            self._cancel_debounce()
            self._task = asyncio.create_task(self._run())
            return
        self._cancel_debounce()
        self._debounce = asyncio.create_task(self._after_debounce())

    async def _after_debounce(self) -> None:
        await asyncio.sleep(self._debounce_seconds)
        self._debounce = None
        if not self._stopped and (self._task is None or self._task.done()):
            self._task = asyncio.create_task(self._run())

    def _cancel_debounce(self) -> None:
        if self._debounce is not None and self._debounce is not asyncio.current_task():
            self._debounce.cancel()
        self._debounce = None

    async def _run(self) -> None:
        while not self._stopped:
            self._rerun = False
            await self._extract_once()
            if not self._rerun:
                return

    def _window(self) -> list[_Turn]:
        horizon = self._ticks() - self._window_seconds
        self._turns = [t for t in self._turns if t.at >= horizon]
        return self._turns

    async def _extract_once(self) -> None:
        turns = self._window()
        seq = turns[-1].seq if turns else self._extracted_seq
        transcript = "\n".join(t.text for t in turns)
        recent = "\n".join(t.text for t in turns if t.seq > self._extracted_seq)
        started = now_ms()
        try:
            if self._extractor is None:
                raise ExtractionError("no_extractor")
            result = await self._extractor.extract(transcript, self._promises)
            merged = self._merge(result.drafts, transcript, recent)
            if self._stopped:
                return
            await self._store.save(merged.promises, merged.changes)
        except ExtractionError as error:
            log_event("extraction_failed", session_id=self._session_id, error=str(error))
            await self._on_notes(NotesFailed(seq))
            return
        except Exception as error:  # a database error must not end the call
            log_event("extraction_failed", session_id=self._session_id, error=type(error).__name__)
            await self._on_notes(NotesFailed(seq))
            return
        self._promises = merged.promises
        self._extracted_seq = max(self._extracted_seq, seq)
        log_event(
            "extraction",
            session_id=self._session_id,
            seq=seq,
            promise_count=len(merged.promises),
            change_count=len(merged.changes),
            latency_ms=round(now_ms() - started, 1),
        )
        await self._on_notes(NotesUpdated(merged.promises, merged.changes, seq))
        if result.objection and not self._stopped:
            await self._on_objection()

    def _merge(self, drafts: Sequence[PromiseDraft], transcript: str, recent: str) -> MergeResult:
        result = apply_extraction(
            self._promises,
            drafts,
            transcript=transcript,
            recent=recent,
            zone=self._zone,
            now=self._clock(),
        )
        if result.rejected:
            log_event("grounding_rejected", session_id=self._session_id, count=result.rejected)
        return result.merged

    async def clear(self) -> None:
        """An objection: stop, forget the transcript, delete the notes and pending work."""
        await self.stop()
        self._promises = ()
        await self._store.delete_all()

    async def stop(self) -> None:
        """End of session: drop the transcript. Never cancels the task it is called from."""
        self._stopped = True
        self._turns.clear()
        self._cancel_debounce()
        task = self._task
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._task = None
