"""Runs the follow-up call: carries out the effects of `FollowupMachine` (AGENTS.md 7.5)."""

from typing import Any

from app.domain.followup import (
    ConfirmCallbacks,
    DisableCallbacks,
    FollowupMachine,
    RecordOutcome,
    RecordUserReport,
    Reschedule,
    RescheduleResult,
    WithdrawConsent,
)
from app.services.consent import ConsentService
from app.services.followups import FollowupService
from app.services.live_session import LiveSession, SessionContext


class FollowupSession(LiveSession):
    def __init__(
        self,
        context: SessionContext,
        *,
        machine: FollowupMachine,
        user_id: str,
        promise_id: str,
        consent: ConsentService,
        followups: FollowupService,
    ) -> None:
        super().__init__(context)
        self._machine = machine
        self._user_id = user_id
        self._promise_id = promise_id
        self._consent = consent
        self._followups = followups

    @property
    def promise_id(self) -> str:
        return self._promise_id

    @property
    def state_name(self) -> str:
        return self._machine.state.value

    def _start_effects(self) -> list[Any]:
        return list(self._machine.start())

    def _machine_handle(self, event: Any) -> list[Any]:
        return list(self._machine.handle(event))

    async def _run_specific(self, effect: Any) -> None:
        match effect:
            case RecordOutcome(status=status):
                await self._followups.record_outcome(promise_id=self._promise_id, status=status)
            case RecordUserReport(due_at=due_at, has_time=has_time):
                await self._followups.record_user_report(
                    promise_id=self._promise_id,
                    session_id=self.session_id,
                    due_at=due_at,
                    has_time=has_time,
                )
            case ConfirmCallbacks():
                await self._consent.confirm(user_id=self._user_id, call_sid=self.call_sid)
            case WithdrawConsent():
                await self._consent.withdraw(
                    user_id=self._user_id, call_sid=self.call_sid, reason="stop"
                )
            case DisableCallbacks():
                await self._consent.withdraw(
                    user_id=self._user_id, call_sid=self.call_sid, reason="wrong_person"
                )
            case Reschedule(at=at):
                self.spawn(self._reschedule(at))
            case _:
                self._log("unhandled_effect", kind=type(effect).__name__)

    async def _reschedule(self, at: Any) -> None:
        outcome = await self._followups.reschedule(promise_id=self._promise_id, at=at)
        await self.dispatch(RescheduleResult(outcome.refusal, outcome.run_at))
