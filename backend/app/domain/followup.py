"""The follow-up call as a pure state machine (AGENTS.md 7.5, and 4.5 for F15).

Flow: generic opening, then right person and good time, then the specific question, then the
outcome. The opening never mentions the company, amount or reference. Closing an email does not
mean the service happened: only the result being checked is marked.
"""

from dataclasses import dataclass
from datetime import datetime, tzinfo
from enum import StrEnum

from app.domain import scripts
from app.domain.answers import (
    Outcome,
    classify_outcome,
    is_not_now,
    is_stop,
    is_wrong_person,
    yes_no,
)
from app.domain.commands import Command, contains, parse_command, split_wake, words
from app.domain.conversation import (
    CancelAllTimers,
    CancelTimer,
    EndCall,
    Heard,
    HungUp,
    Interrupted,
    KeyPressed,
    Say,
    SpeechFinished,
    StartTimer,
    Timer,
    TimerFired,
)
from app.domain.due_dates import resolve_due
from app.domain.objection import is_objection
from app.domain.promise import Promise, Status
from app.domain.recap import chase_facts, cutoff
from app.domain.scheduling import JobKind, plan_check
from app.domain.speech import estimate_seconds, spoken_due


class FollowupState(StrEnum):
    OPENING = "OPENING"
    QUESTION = "QUESTION"
    OFFER_FACTS = "OFFER_FACTS"
    AFTER_FACTS = "AFTER_FACTS"
    ASK_WHEN = "ASK_WHEN"
    CONFIRM_NEW_DATE = "CONFIRM_NEW_DATE"
    RESCHEDULING = "RESCHEDULING"
    WAITING = "WAITING"  # F15: the user is adding the company
    ANNOUNCING = "ANNOUNCING"
    RECALL = "RECALL"  # F15: merged with the company, silent until asked
    CLOSING = "CLOSING"
    ENDED = "ENDED"


class _Speech(StrEnum):
    ASK = "ask"  # expects an answer
    CLOSING = "closing"
    QUIET = "quiet"  # nothing follows
    ANNOUNCEMENT = "announcement"


_ANSWER_STATES = frozenset(
    {
        FollowupState.OPENING,
        FollowupState.QUESTION,
        FollowupState.OFFER_FACTS,
        FollowupState.AFTER_FACTS,
        FollowupState.ASK_WHEN,
        FollowupState.CONFIRM_NEW_DATE,
    }
)
_MERGED_STATES = frozenset({FollowupState.WAITING, FollowupState.ANNOUNCING, FollowupState.RECALL})


# ---- follow-up events and effects ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RescheduleResult:
    refusal: str | None
    at: datetime | None


@dataclass(frozen=True, slots=True)
class RecordOutcome:
    status: Status


@dataclass(frozen=True, slots=True)
class RecordUserReport:
    """The user said the company gave a new date. Kept as "you told me", linked to the original."""

    due_at: datetime
    has_time: bool


@dataclass(frozen=True, slots=True)
class ConfirmCallbacks:
    """The right person answered and agreed to talk: the one-a-day limit for new numbers lifts."""


@dataclass(frozen=True, slots=True)
class WithdrawConsent:
    pass


@dataclass(frozen=True, slots=True)
class DisableCallbacks:
    """Wrong person: give no details and never call this number again."""


@dataclass(frozen=True, slots=True)
class Reschedule:
    at: datetime


FollowupEvent = (
    Heard | KeyPressed | SpeechFinished | Interrupted | TimerFired | HungUp | RescheduleResult
)
FollowupEffect = (
    Say
    | StartTimer
    | CancelTimer
    | CancelAllTimers
    | EndCall
    | RecordOutcome
    | RecordUserReport
    | ConfirmCallbacks
    | WithdrawConsent
    | DisableCallbacks
    | Reschedule
)


@dataclass(frozen=True, slots=True)
class FollowupConfig:
    wake_phrases: tuple[str, ...]
    zone: tzinfo
    promise: Promise  # the company commitment being checked
    requirement: Promise | None  # the customer's own deadline from the same call, if still ahead
    call_day: str  # "Thursday"
    kind: JobKind
    reverse_merge: bool
    max_session_seconds: float
    answer_timeout_seconds: float = 10.0


class FollowupMachine:
    def __init__(self, config: FollowupConfig) -> None:
        self._config = config
        self.state = FollowupState.OPENING
        self.outcome: Status | None = None
        self._speech_id = 0
        self._speech: _Speech | None = None
        self._retried = False
        self._end_reason = "done"
        self._new_date: tuple[datetime, bool] | None = None

    def start(self) -> list[FollowupEffect]:
        """The opening line is Twilio's welcome greeting, so wait for it before timing out."""
        opening = estimate_seconds(scripts.FOLLOWUP_OPENING)
        return [
            StartTimer(Timer.SESSION_LIMIT, self._config.max_session_seconds),
            StartTimer(Timer.ANSWER_TIMEOUT, opening + self._config.answer_timeout_seconds),
        ]

    def handle(self, event: FollowupEvent) -> list[FollowupEffect]:
        if self.state is FollowupState.ENDED:
            return []
        match event:
            case Heard():
                return self._heard(event)
            case KeyPressed(digit="9"):
                return self._close(scripts.GOODBYE, reason="dtmf")
            case SpeechFinished(speech_id=speech_id):
                return self._speech_finished(speech_id)
            case TimerFired(timer=timer):
                return self._timer(timer)
            case RescheduleResult(refusal=refusal, at=at):
                return self._rescheduled(refusal, at)
            case HungUp():
                self.state = FollowupState.ENDED
                return [CancelAllTimers()]
        return []

    # ---- answers -----------------------------------------------------------------------------

    def _heard(self, event: Heard) -> list[FollowupEffect]:
        if self.state in _MERGED_STATES:
            return self._heard_merged(event)
        if not event.final or self.state in (FollowupState.CLOSING, FollowupState.RESCHEDULING):
            return []
        text = event.text
        if is_stop(text):
            return [WithdrawConsent(), *self._close(scripts.STOP_CALLING, reason="stop")]
        effects: list[FollowupEffect] = [CancelTimer(Timer.ANSWER_TIMEOUT)]
        match self.state:
            case FollowupState.OPENING:
                return effects + self._opening_answer(text)
            case FollowupState.QUESTION:
                return effects + self._outcome_answer(text, event.at)
            case FollowupState.OFFER_FACTS:
                return effects + self._facts_answer(text)
            case FollowupState.AFTER_FACTS:
                return effects + self._after_facts_answer(text)
            case FollowupState.ASK_WHEN:
                return effects + self._when_answer(text, event.at)
            case FollowupState.CONFIRM_NEW_DATE:
                return effects + self._new_date_answer(text, event.at)
        return []

    def _opening_answer(self, text: str) -> list[FollowupEffect]:
        if is_wrong_person(text):
            return self._wrong_person()
        if is_not_now(text):
            return [ConfirmCallbacks(), *self._ask(scripts.ASK_WHEN, FollowupState.ASK_WHEN)]
        answer = yes_no(text)
        if answer is True:
            return [ConfirmCallbacks(), *self._ask(self._question(), FollowupState.QUESTION)]
        if answer is False:
            return self._wrong_person()
        return self._retry(scripts.FOLLOWUP_OPENING_RETRY)

    def _outcome_answer(self, text: str, at: datetime) -> list[FollowupEffect]:
        now = at.astimezone(self._config.zone)
        new_date = resolve_due(text, now)
        outcome = classify_outcome(text, mentions_date=new_date.at is not None)
        cutoff_line = self._cutoff(at)
        match outcome:
            case Outcome.KEPT:
                self.outcome = Status.KEPT
                return [RecordOutcome(Status.KEPT), *self._close(scripts.kept(cutoff_line))]
            case Outcome.PARTIAL:
                self.outcome = Status.PARTIAL
                line = scripts.partial(self._config.promise.expected_detail, cutoff_line)
                return [RecordOutcome(Status.PARTIAL), *self._ask(line, FollowupState.OFFER_FACTS)]
            case Outcome.BROKEN:
                return self._not_happened(cutoff_line, at)
            case Outcome.NOT_CHECKED:
                return self._ask(scripts.ASK_WHEN, FollowupState.ASK_WHEN)
            case Outcome.OTHER_DATE if new_date.at is not None:
                self._new_date = (new_date.at, new_date.has_time)
                spoken = spoken_due(new_date.at, has_time=new_date.has_time)
                return [
                    RecordUserReport(new_date.at, new_date.has_time),
                    *self._ask(scripts.other_date(spoken), FollowupState.CONFIRM_NEW_DATE),
                ]
            case Outcome.WRONG_PERSON:
                return self._wrong_person()
        return self._retry(scripts.question_retry(self._question()))

    def _not_happened(self, cutoff_line: str | None, at: datetime) -> list[FollowupEffect]:
        promise = self._config.promise
        due = promise.due_at
        if self._config.kind is JobKind.PROGRESS and due is not None and due > at:
            # The promise has not expired yet: never call it broken.
            spoken = spoken_due(due.astimezone(self._config.zone), has_time=promise.due_has_time)
            return self._ask(scripts.not_yet(spoken, cutoff_line), FollowupState.OFFER_FACTS)
        self.outcome = Status.BROKEN
        line = scripts.broken(cutoff_line)
        return [RecordOutcome(Status.BROKEN), *self._ask(line, FollowupState.OFFER_FACTS)]

    def _facts_answer(self, text: str) -> list[FollowupEffect]:
        answer = yes_no(text)
        if answer is True:
            return self._read_facts()
        if answer is False:
            return self._close(scripts.GOODBYE)
        return self._retry(scripts.OFFER_FACTS)

    def _after_facts_answer(self, text: str) -> list[FollowupEffect]:
        if self._config.reverse_merge and _asks_to_wait(text, self._config.wake_phrases):
            return self._wait()
        answer = yes_no(text)
        if answer is True:
            return self._read_facts()
        if self._config.reverse_merge and answer is False:
            return self._ask(scripts.recall_offer(self._wake), FollowupState.AFTER_FACTS)
        return self._close(scripts.GOODBYE)

    def _when_answer(self, text: str, at: datetime) -> list[FollowupEffect]:
        due = resolve_due(text, at.astimezone(self._config.zone))
        if due.at is not None:
            when = due.at if due.has_time else due.at.replace(hour=10, minute=0)
            self.state = FollowupState.RESCHEDULING
            return [Reschedule(when)]
        if yes_no(text) is False:
            return self._close(scripts.NO_RESCHEDULE)
        return self._retry(scripts.ASK_WHEN, give_up=scripts.NO_RESCHEDULE)

    def _new_date_answer(self, text: str, at: datetime) -> list[FollowupEffect]:
        answer = yes_no(text)
        if answer is True and self._new_date is not None:
            due_at, has_time = self._new_date
            plan = plan_check(
                due_at=due_at, due_has_time=has_time, cutoff=None, now=at, zone=self._config.zone
            )
            if plan.run_at is not None:
                self.state = FollowupState.RESCHEDULING
                return [Reschedule(plan.run_at)]
        if answer is None:
            return self._retry(scripts.OFFER_FACTS)
        return self._close(scripts.GOODBYE)

    # ---- F15: merged with the company again ---------------------------------------------------

    def _heard_merged(self, event: Heard) -> list[FollowupEffect]:
        if is_objection(event.text):
            return self._close(scripts.FOLLOWUP_OBJECTION, reason="objection")
        split = split_wake(event.text, self._config.wake_phrases)
        if split is None or not event.final:
            return []  # silent through hold music, menus and the conversation; nothing is kept
        command = parse_command(split[1])
        if command is Command.LEAVE:
            return self._close(scripts.GOODBYE)
        if command is Command.START and self.state is FollowupState.WAITING:
            # A fresh introduction: any earlier disclosure does not carry over.
            self.state = FollowupState.ANNOUNCING
            return [self._say(scripts.ANNOUNCEMENT, _Speech.ANNOUNCEMENT)]
        if command is Command.READ_PRIOR and self.state is FollowupState.RECALL:
            # Only after the fresh introduction, and only the promise the user asked for.
            return [self._say(self._facts(), _Speech.QUIET)]
        return []

    def _wait(self) -> list[FollowupEffect]:
        self.state = FollowupState.WAITING
        return [
            CancelTimer(Timer.ANSWER_TIMEOUT),
            self._say(scripts.waiting_ack(self._wake), _Speech.QUIET),
        ]

    # ---- speech and timers -------------------------------------------------------------------

    def _question(self) -> str:
        promise = self._config.promise
        return scripts.followup_question(
            promise.success_test, promise.action.value, self._config.call_day, promise.what
        )

    def _cutoff(self, at: datetime) -> str | None:
        requirement = self._config.requirement
        if requirement is None or requirement.due_at is None or requirement.due_at <= at:
            return None
        return cutoff(requirement, self._config.zone)

    def _facts(self) -> str:
        return chase_facts(
            self._config.promise, call_day=self._config.call_day, zone=self._config.zone
        )

    def _read_facts(self) -> list[FollowupEffect]:
        return self._ask(f"{self._facts()} {scripts.OFFER_REPEAT}", FollowupState.AFTER_FACTS)

    def _ask(self, line: str, state: FollowupState) -> list[FollowupEffect]:
        if state is not self.state:
            self._retried = False
        self.state = state
        return [self._say(line, _Speech.ASK)]

    def _retry(self, line: str, *, give_up: str = scripts.GIVE_UP) -> list[FollowupEffect]:
        if self._retried:
            return self._close(give_up, reason="unclear")
        self._retried = True
        return [self._say(line, _Speech.ASK)]

    def _wrong_person(self) -> list[FollowupEffect]:
        return [DisableCallbacks(), *self._close(scripts.WRONG_PERSON, reason="wrong_person")]

    def _close(self, line: str, *, reason: str = "done") -> list[FollowupEffect]:
        self._end_reason = reason
        self.state = FollowupState.CLOSING
        return [CancelAllTimers(), self._say(line, _Speech.CLOSING)]

    def _say(self, text: str, kind: _Speech) -> Say:
        self._speech_id += 1
        self._speech = kind
        return Say(text, self._speech_id)

    def _speech_finished(self, speech_id: int) -> list[FollowupEffect]:
        if speech_id != self._speech_id or self._speech is None:
            return []
        kind, self._speech = self._speech, None
        if kind is _Speech.CLOSING:
            self.state = FollowupState.ENDED
            return [EndCall(self._end_reason)]
        if kind is _Speech.ANNOUNCEMENT and self.state is FollowupState.ANNOUNCING:
            self.state = FollowupState.RECALL
        if kind is _Speech.ASK and self.state in _ANSWER_STATES:
            return [StartTimer(Timer.ANSWER_TIMEOUT, self._config.answer_timeout_seconds)]
        return []

    def _timer(self, timer: Timer) -> list[FollowupEffect]:
        if timer is Timer.SESSION_LIMIT:
            return self._close(scripts.GIVE_UP, reason="session_limit")
        if timer is Timer.ANSWER_TIMEOUT and self.state in _ANSWER_STATES:
            if self.state is FollowupState.OPENING:
                return self._retry(scripts.FOLLOWUP_OPENING_RETRY)
            if self.state is FollowupState.QUESTION:
                return self._retry(scripts.question_retry(self._question()))
            return self._close(scripts.GOODBYE, reason="no_answer")
        return []

    def _rescheduled(self, refusal: str | None, at: datetime | None) -> list[FollowupEffect]:
        if self.state is not FollowupState.RESCHEDULING:
            return []
        if refusal is None and at is not None:
            local = at.astimezone(self._config.zone)
            return self._close(scripts.rescheduled(f"at {spoken_due(local, has_time=True)}"))
        return self._close(scripts.cant_reschedule(refusal or ""))

    @property
    def _wake(self) -> str:
        return self._config.wake_phrases[0]

    @property
    def end_reason(self) -> str:
        return self._end_reason


def _asks_to_wait(text: str, wake_phrases: tuple[str, ...]) -> bool:
    split = split_wake(text, wake_phrases)
    if split is not None:
        return parse_command(split[1]) is Command.WAIT
    spoken = words(text)
    return any(contains(spoken, p) for p in ("wait", "hold on", "hang on"))
