"""Runs the witnessed call: carries out the effects of `SessionMachine` (AGENTS.md 4.1)."""

from collections.abc import Callable
from typing import Any

from app.db.database import Database
from app.domain.conversation import SessionKind
from app.domain.limits import ConsentKind
from app.domain.session import (
    AddToTranscript,
    DeleteNotes,
    MarkAnnounced,
    MarkPractice,
    MarkReadBack,
    NotesFailed,
    NotesUpdated,
    ObjectionDetected,
    PracticeCallbackResult,
    RecordConsent,
    RequestExtraction,
    SchedulePracticeCallback,
    SessionMachine,
    SetTimeZone,
)
from app.services.consent import ConsentService
from app.services.extraction import ExtractionPipeline, NotesCallback, ObjectionCallback
from app.services.followups import FollowupService
from app.services.live_session import LiveSession, SessionContext

PipelineFactory = Callable[[NotesCallback, ObjectionCallback], ExtractionPipeline]


class WitnessSession(LiveSession):
    def __init__(
        self,
        context: SessionContext,
        *,
        machine: SessionMachine,
        user_id: str,
        db: Database,
        consent: ConsentService,
        followups: FollowupService,
        make_pipeline: PipelineFactory,
    ) -> None:
        super().__init__(context)
        self._machine = machine
        self._user_id = user_id
        self._db = db
        self._consent = consent
        self._followups = followups
        self._pipeline = make_pipeline(self._on_notes, self._on_objection)

    async def _on_notes(self, event: NotesUpdated | NotesFailed) -> None:
        await self.dispatch(event)
        if isinstance(event, NotesUpdated):
            self.observer.notes(event.promises)

    async def _on_objection(self) -> None:
        await self.dispatch(ObjectionDetected())

    @property
    def machine(self) -> SessionMachine:
        return self._machine

    @property
    def has_pending_work(self) -> bool:
        return super().has_pending_work or self._pipeline.busy

    @property
    def state_name(self) -> str:
        return self._machine.state.value

    def _start_effects(self) -> list[Any]:
        return list(self._machine.start())

    def _machine_handle(self, event: Any) -> list[Any]:
        return list(self._machine.handle(event))

    async def _run_specific(self, effect: Any) -> None:
        match effect:
            case AddToTranscript(text=text, seq=seq):
                self._pipeline.add(seq, text)
            case RequestExtraction(urgent=urgent):
                self._pipeline.request(urgent=urgent)
            case MarkAnnounced():
                async with self._db.unit() as repo:
                    await repo.sessions.mark_announced(self.session_id, self._clock())
                self._log("announced")
            case MarkPractice():
                async with self._db.unit() as repo:
                    await repo.sessions.set_kind(self.session_id, SessionKind.PRACTICE)
            case MarkReadBack(promise_ids=ids):
                async with self._db.unit() as repo:
                    await repo.promises.mark_read_back(ids, self._clock())
                self.observer.read_back()
            case RecordConsent(granted=granted):
                kind = (
                    ConsentKind.PRACTICE_CALLBACK
                    if self._machine.is_practice
                    else ConsentKind.CALLBACK
                )
                await self._consent.record(
                    user_id=self._user_id, kind=kind, granted=granted, call_sid=self.call_sid
                )
            case SetTimeZone(zone=zone):
                async with self._db.unit() as repo:
                    await repo.users.set_timezone(self._user_id, zone)
                self._pipeline.set_zone(zone)
            case DeleteNotes():
                await self._pipeline.clear()
                self.observer.notes(())
                self._log("notes_deleted")
            case SchedulePracticeCallback():
                self.spawn(self._schedule_practice())
            case _:
                self._log("unhandled_effect", kind=type(effect).__name__)

    async def _schedule_practice(self) -> None:
        outcome = await self._followups.schedule_practice(self.session_id)
        await self.dispatch(PracticeCallbackResult(outcome.refusal))

    async def _state_changed(self, before: str) -> None:
        async with self._db.unit() as repo:
            await repo.sessions.set_state(self.session_id, self.state_name)

    async def _on_close(self) -> None:
        await self._pipeline.stop()
