"""The witnessed call as a pure state machine (AGENTS.md 4.1).

`SessionMachine.handle(event)` returns effects and never performs I/O, so every product rule here is
unit-testable:

1. Silent by default: in LISTENING nothing is said unless the wake phrase or an objection is heard.
2. Announce first: nothing reaches the transcript before the announcement has finished playing.
3. Leave when asked: an objection says one sentence, deletes the notes and ends our leg.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import tzinfo
from enum import StrEnum

from app.domain import scripts
from app.domain.answers import is_bare_answer, time_zone_answer, yes_no
from app.domain.commands import Command, parse_command, split_wake, words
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
    SwitchVoice,
    Timer,
    TimerFired,
    Voice,
)
from app.domain.numbers import spoken_numbers
from app.domain.objection import is_objection
from app.domain.promise import Change, Promise, has_cue
from app.domain.recap import AskedKey, compose_changes, compose_recap
from app.domain.redact import is_sensitive_turn, redact


class State(StrEnum):
    GREETING = "GREETING"
    CONSENT = "CONSENT"
    WAITING_FOR_MERGE = "WAITING_FOR_MERGE"
    ANNOUNCING = "ANNOUNCING"
    LISTENING = "LISTENING"
    RECAPPING = "RECAPPING"
    AWAITING_REPLY = "AWAITING_REPLY"
    PRACTICE = "PRACTICE"
    LEAVING = "LEAVING"
    ENDED = "ENDED"


class LeaveReason(StrEnum):
    OBJECTION = "objection"
    COMMAND = "command"
    SESSION_LIMIT = "session_limit"
    PRACTICE_DONE = "practice_done"


class _Speech(StrEnum):
    """What a line was for, so the machine knows what to do once it has played."""

    PROMPT = "prompt"
    ANNOUNCEMENT = "announcement"
    HOLD = "hold"
    RECAP = "recap"
    NOTHING = "nothing"
    CORRECTION = "correction"
    QUESTION = "question"
    LEAVE = "leave"
    PRACTICE_INTRO = "practice_intro"
    PRACTICE_REP = "practice_rep"
    PRACTICE_PROMPT = "practice_prompt"


class _Practice(StrEnum):
    OFF = "off"
    INTRO = "intro"
    REP = "rep"
    TRY_RECAP = "try_recap"
    TRY_CORRECTION = "try_correction"
    ASK_CALLBACK = "ask_callback"


_START_STATES = frozenset({State.GREETING, State.CONSENT, State.WAITING_FOR_MERGE})
_EXTRACTING_STATES = frozenset({State.LISTENING, State.RECAPPING, State.AWAITING_REPLY})
_ANSWERED_SPEECH = frozenset({_Speech.RECAP, _Speech.CORRECTION, _Speech.QUESTION})


# ---- session-specific events ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NotesUpdated:
    """Extraction finished and the promises were saved. Covers transcript turns up to `seq`."""

    promises: tuple[Promise, ...]
    changes: tuple[Change, ...]
    seq: int


@dataclass(frozen=True, slots=True)
class NotesFailed:
    seq: int


@dataclass(frozen=True, slots=True)
class ObjectionDetected:
    """The extractor flagged an objection the keyword rules missed."""


@dataclass(frozen=True, slots=True)
class PracticeCallbackResult:
    refusal: str | None  # None when the callback was scheduled


# ---- session-specific effects --------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AddToTranscript:
    text: str  # already redacted
    seq: int


@dataclass(frozen=True, slots=True)
class RequestExtraction:
    urgent: bool


@dataclass(frozen=True, slots=True)
class MarkAnnounced:
    pass


@dataclass(frozen=True, slots=True)
class MarkPractice:
    pass


@dataclass(frozen=True, slots=True)
class MarkReadBack:
    promise_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RecordConsent:
    granted: bool


@dataclass(frozen=True, slots=True)
class SetTimeZone:
    zone: str


@dataclass(frozen=True, slots=True)
class DeleteNotes:
    pass


@dataclass(frozen=True, slots=True)
class SchedulePracticeCallback:
    pass


Event = (
    Heard
    | KeyPressed
    | SpeechFinished
    | Interrupted
    | TimerFired
    | HungUp
    | NotesUpdated
    | NotesFailed
    | ObjectionDetected
    | PracticeCallbackResult
)


Effect = (
    Say
    | SwitchVoice
    | StartTimer
    | CancelTimer
    | CancelAllTimers
    | EndCall
    | AddToTranscript
    | RequestExtraction
    | MarkAnnounced
    | MarkPractice
    | MarkReadBack
    | RecordConsent
    | SetTimeZone
    | DeleteNotes
    | SchedulePracticeCallback
)


@dataclass(frozen=True, slots=True)
class SessionConfig:
    wake_phrases: tuple[str, ...]
    zone: tzinfo  # for reading dates back
    known_caller: bool
    needs_time_zone: bool
    max_session_seconds: float
    merge_reminder_seconds: float = 45.0
    reply_window_seconds: float = 12.0
    recap_wait_seconds: float = 1.5
    command_wait_seconds: float = 0.7


class SessionMachine:
    def __init__(self, config: SessionConfig) -> None:
        self._config = config
        self.state = State.GREETING
        self.leave_reason: LeaveReason | None = None
        self._speech_id = 0
        self._speech: _Speech | None = None
        # Wake phrase handling: act once per turn, and wait briefly for command words.
        self._acted_this_turn = False
        self._awaiting_command = False
        # Notes: transcript turns are numbered, and extraction reports which turn it covers.
        self._promises: tuple[Promise, ...] = ()
        self._transcript_seq = 0
        self._notes_seq = 0
        self._recap_pending = False
        self._expecting_update_from: int | None = None
        self._close_after_update = False
        self._queued_speech: str | None = None
        self._pending_read: tuple[str, ...] = ()
        self._asked: set[AskedKey] = set()
        self._drop_next_turn = False
        # Greeting and consent.
        self._consent_reprompted = False
        self._asking_time_zone = False
        self._zone_known = not config.needs_time_zone
        self._reminded = False
        self._practice = _Practice.OFF

    @property
    def promises(self) -> tuple[Promise, ...]:
        return self._promises

    @property
    def is_practice(self) -> bool:
        return self._practice is not _Practice.OFF

    def start(self) -> list[Effect]:
        """Called once the Conversation Relay session is set up and the greeting is playing.

        A session restored after a restart keeps its state and only restarts the session limit.
        """
        effects: list[Effect] = [StartTimer(Timer.SESSION_LIMIT, self._config.max_session_seconds)]
        if self.state is not State.GREETING:
            return effects
        if self._config.known_caller:
            self.state = State.WAITING_FOR_MERGE
            effects.append(StartTimer(Timer.MERGE_REMINDER, self._config.merge_reminder_seconds))
        else:
            self.state = State.CONSENT
        return effects

    def restore(self, promises: Sequence[Promise], *, announced: bool, practice: bool) -> None:
        """Resume after a process restart: the transcript is gone by design, promises are not."""
        self._promises = tuple(promises)
        if practice:
            self._practice = _Practice.TRY_CORRECTION
        self.state = State.LISTENING if announced or practice else State.WAITING_FOR_MERGE

    def handle(self, event: Event) -> list[Effect]:
        if self.state is State.ENDED:
            return []
        match event:
            case Heard():
                return self._heard(event)
            case KeyPressed(digit=digit):
                return self._key(digit)
            case SpeechFinished(speech_id=speech_id):
                return self._speech_finished(speech_id)
            case Interrupted():
                return self._interrupted()
            case TimerFired(timer=timer):
                return self._timer(timer)
            case NotesUpdated():
                return self._notes_updated(event)
            case NotesFailed():
                return self._notes_failed()
            case ObjectionDetected():
                return self._leave(LeaveReason.OBJECTION)
            case PracticeCallbackResult(refusal=refusal):
                return self._practice_result(refusal)
            case HungUp():
                self.state = State.ENDED
                return [CancelAllTimers()]
        return []

    # ---- speech in -----------------------------------------------------------------------------

    def _heard(self, event: Heard) -> list[Effect]:
        if self.state in (State.GREETING, State.LEAVING):
            return []
        if is_objection(event.text):
            return self._leave(LeaveReason.OBJECTION)
        if self.state is State.PRACTICE:
            return []  # the practice rep is speaking

        split = split_wake(event.text, self._config.wake_phrases)
        effects: list[Effect] = []
        if event.final:
            if split is not None:
                effects += self._capture(split[0])  # only the words before the wake phrase
            elif self._acted_this_turn:
                effects += self._capture(event.text)
            else:
                effects += self._final_text(event.text)
            if split is None and self._awaiting_command:
                self._awaiting_command = False
                effects.append(CancelTimer(Timer.COMMAND_WAIT))

        if split is not None and not self._acted_this_turn:
            command = parse_command(split[1])
            if command is None and not event.final:
                # The command words may still be arriving as partial prompts.
                if not self._awaiting_command:
                    self._awaiting_command = True
                    effects.append(
                        StartTimer(Timer.COMMAND_WAIT, self._config.command_wait_seconds)
                    )
            else:
                effects += self._command(command or Command.RECAP, split[1])

        if event.final:
            self._acted_this_turn = False
        return effects

    def _final_text(self, text: str) -> list[Effect]:
        if self.state is State.CONSENT:
            return self._consent_answer(text)
        if self.state is State.AWAITING_REPLY:
            return self._reply(text)
        if self.state is State.RECAPPING:
            return self._expect_update(self._capture(text))
        if self.state is State.LISTENING:
            return self._capture(text)
        return []  # before the announcement: discarded, never stored or logged

    def _capture(self, text: str) -> list[Effect]:
        """Add a final prompt to the transcript, after redaction."""
        if self.state not in _EXTRACTING_STATES or not text.strip():
            return []
        if self._drop_next_turn:
            self._drop_next_turn = False
            return []
        if is_sensitive_turn(text):
            self._drop_next_turn = True  # the number itself often follows in the next turn
            return []
        clean = redact(text)
        self._transcript_seq += 1
        return [
            AddToTranscript(clean, self._transcript_seq),
            RequestExtraction(urgent=has_cue(clean)),
        ]

    def _expect_update(self, captured: list[Effect]) -> list[Effect]:
        """The words may be a correction or a missing detail: extract now and read the change."""
        if not captured:
            return []
        self._expecting_update_from = self._transcript_seq
        return [
            RequestExtraction(urgent=True) if isinstance(e, RequestExtraction) else e
            for e in captured
        ]

    def _time_zone_answer(self, text: str) -> list[Effect]:
        self._asking_time_zone = False
        zone = time_zone_answer(text)
        if zone is None:
            return []
        self._zone_known = True
        return [SetTimeZone(zone)]

    def _consent_answer(self, text: str) -> list[Effect]:
        if self._asking_time_zone:
            return [*self._time_zone_answer(text), *self._ready()]
        answer = yes_no(text)
        if answer is True:
            if not self._zone_known:
                self._asking_time_zone = True
                line = f"{scripts.CONSENT_YES} {scripts.ASK_TIME_ZONE}"
                return [RecordConsent(True), self._say(line, _Speech.PROMPT)]
            return [RecordConsent(True), *self._ready(scripts.CONSENT_YES)]
        if answer is False:
            return [RecordConsent(False), *self._ready(scripts.CONSENT_NO)]
        if not self._consent_reprompted:
            self._consent_reprompted = True
            return [self._say(scripts.CONSENT_REPEAT, _Speech.PROMPT)]
        return self._ready()  # no clear answer: no consent is recorded, so no callbacks

    def _ready(self, prefix: str | None = None) -> list[Effect]:
        self.state = State.WAITING_FOR_MERGE
        line = " ".join(p for p in (prefix, scripts.ready(self._wake)) if p)
        return [
            self._say(line, _Speech.PROMPT),
            StartTimer(Timer.MERGE_REMINDER, self._config.merge_reminder_seconds),
        ]

    def _reply(self, text: str) -> list[Effect]:
        """Within the reply window: a yes, a correction or a missing detail, no wake phrase."""
        if self._practice is _Practice.ASK_CALLBACK:
            return self._practice_callback_answer(text)
        if is_bare_answer(text):
            self.state = State.LISTENING
            return [CancelTimer(Timer.REPLY_WINDOW)]
        captured = self._expect_update(self._capture(text))
        if captured:
            captured.append(StartTimer(Timer.REPLY_WINDOW, self._config.reply_window_seconds))
        return captured

    # ---- commands ----------------------------------------------------------------------------

    def _command(self, command: Command, after: str) -> list[Effect]:
        self._acted_this_turn = True
        effects: list[Effect] = []
        if self._awaiting_command:
            self._awaiting_command = False
            effects.append(CancelTimer(Timer.COMMAND_WAIT))
        if command is Command.LEAVE:
            return effects + self._leave(LeaveReason.COMMAND)

        if self.state in (State.CONSENT, State.WAITING_FOR_MERGE):
            if command is Command.START:
                effects += self._announce()
        elif self.state in (State.LISTENING, State.AWAITING_REPLY):
            if command is Command.RECAP:
                effects += self._recap()
            elif command in (Command.CORRECT, Command.ADD):
                effects += self._amend(command, after)
        elif self.state is State.RECAPPING and command in (Command.CORRECT, Command.ADD):
            effects += self._expect_update(self._capture(after))
        return effects

    def _announce(self) -> list[Effect]:
        self.state = State.ANNOUNCING
        return [
            CancelTimer(Timer.MERGE_REMINDER),
            self._say(scripts.ANNOUNCEMENT, _Speech.ANNOUNCEMENT),
        ]

    def _recap(self) -> list[Effect]:
        self.state = State.RECAPPING
        effects: list[Effect] = [CancelTimer(Timer.REPLY_WINDOW)]
        if self._transcript_seq > self._notes_seq:
            if not self._recap_pending:
                self._recap_pending = True
                effects += [
                    RequestExtraction(urgent=True),
                    StartTimer(Timer.RECAP_WAIT, self._config.recap_wait_seconds),
                    self._say(scripts.ONE_MOMENT, _Speech.HOLD),
                ]
            return effects
        return effects + self._speak_recap()

    def _speak_recap(self) -> list[Effect]:
        self._recap_pending = False
        recap = compose_recap(self._promises, zone=self._config.zone, asked=frozenset(self._asked))
        if recap is None:
            return [self._say(scripts.NOTHING_FOUND, _Speech.NOTHING)]
        if recap.question is not None:
            self._asked.add(recap.question.key)  # never asked twice
        self._pending_read = recap.read_ids
        text = recap.text
        if self._practice is _Practice.TRY_RECAP:
            self._practice = _Practice.TRY_CORRECTION
            text = f"{text} {scripts.PRACTICE_CORRECTION_HINT}"
        return [self._say(text, _Speech.RECAP)]

    def _amend(self, command: Command, after: str) -> list[Effect]:
        details = after.split(maxsplit=1)[1] if command is Command.ADD and " " in after else after
        has_details = len(words(details)) >= 3 or bool(spoken_numbers(details))
        if not has_details:
            self.state = State.RECAPPING
            line = scripts.WHAT_TO_CHANGE if command is Command.CORRECT else scripts.WHAT_TO_NOTE
            return [CancelTimer(Timer.REPLY_WINDOW), self._say(line, _Speech.QUESTION)]
        self.state = State.AWAITING_REPLY
        effects = self._expect_update(self._capture(after))
        effects.append(StartTimer(Timer.REPLY_WINDOW, self._config.reply_window_seconds))
        return effects

    # ---- keypad ------------------------------------------------------------------------------

    def _key(self, digit: str) -> list[Effect]:
        if self.state is State.LEAVING:
            return []
        if digit == "9":
            return self._leave(LeaveReason.COMMAND)
        if self.state in _START_STATES:
            if digit == "1":
                return self._announce()
            if digit == "2":
                return self._start_practice()
        return []

    # ---- our speech ----------------------------------------------------------------------------

    def _say(self, text: str, kind: _Speech) -> Say:
        self._speech_id += 1
        self._speech = kind
        return Say(text, self._speech_id)

    def _speech_finished(self, speech_id: int) -> list[Effect]:
        if speech_id != self._speech_id or self._speech is None:
            return []  # an older line, superseded
        kind, self._speech = self._speech, None

        if kind is _Speech.ANNOUNCEMENT and self.state is State.ANNOUNCING:
            self.state = State.LISTENING
            return [MarkAnnounced()]
        if kind in _ANSWERED_SPEECH:
            effects: list[Effect] = []
            if kind is _Speech.RECAP and self._pending_read:
                effects.append(MarkReadBack(self._pending_read))
                self._pending_read = ()
            if self._queued_speech is not None:
                line, self._queued_speech = self._queued_speech, None
                return [*effects, self._say(line, _Speech.CORRECTION)]
            self.state = State.AWAITING_REPLY
            return [*effects, StartTimer(Timer.REPLY_WINDOW, self._config.reply_window_seconds)]
        if kind is _Speech.NOTHING:
            self.state = State.LISTENING
            return []
        if kind is _Speech.LEAVE:
            self.state = State.ENDED
            return [EndCall(str(self.leave_reason or LeaveReason.COMMAND))]
        if kind is _Speech.PRACTICE_INTRO:
            return self._practice_rep()
        if kind is _Speech.PRACTICE_REP:
            self._practice = _Practice.TRY_RECAP
            return [
                SwitchVoice(Voice.WITNESS),
                self._say(scripts.practice_prompt_wake(self._wake), _Speech.PRACTICE_PROMPT),
            ]
        if kind is _Speech.PRACTICE_PROMPT:
            self.state = State.LISTENING
        return []

    def _interrupted(self) -> list[Effect]:
        if self.state is State.ANNOUNCING:
            # The announcement must play through before anything is noted: start it again.
            return [self._say(scripts.ANNOUNCEMENT, _Speech.ANNOUNCEMENT)]
        if self.state is State.RECAPPING:
            self._speech = None
            self._recap_pending = False
            self._queued_speech = None
            self.state = State.LISTENING
            return [CancelTimer(Timer.RECAP_WAIT)]
        return []

    # ---- timers ------------------------------------------------------------------------------

    def _timer(self, timer: Timer) -> list[Effect]:
        if timer is Timer.SESSION_LIMIT:
            return self._leave(LeaveReason.SESSION_LIMIT)
        if timer is Timer.MERGE_REMINDER:
            if self.state is State.WAITING_FOR_MERGE and not self._reminded:
                self._reminded = True
                return [self._say(scripts.merge_reminder(self._wake), _Speech.PROMPT)]
            return []
        if timer is Timer.COMMAND_WAIT:
            if self._awaiting_command:
                self._awaiting_command = False
                if not self._acted_this_turn:
                    return self._command(Command.RECAP, "")
            return []
        if timer is Timer.RECAP_WAIT:
            return self._speak_recap() if self._recap_pending else []
        if timer is Timer.REPLY_WINDOW and self.state is State.AWAITING_REPLY:
            return self._reply_window_closed()
        return []

    def _reply_window_closed(self) -> list[Effect]:
        if self._practice is _Practice.ASK_CALLBACK:
            return self._end_practice(scripts.PRACTICE_DECLINED)
        if self._practice is _Practice.TRY_CORRECTION and self._expecting_update_from is None:
            self._practice = _Practice.ASK_CALLBACK
            return [self._say(scripts.PRACTICE_CALLBACK_QUESTION, _Speech.QUESTION)]
        if self._expecting_update_from is not None:
            self._close_after_update = True  # a correction is being extracted: wait for it
            return []
        self.state = State.LISTENING
        return []

    # ---- notes -------------------------------------------------------------------------------

    def _notes_updated(self, event: NotesUpdated) -> list[Effect]:
        self._promises = event.promises
        self._notes_seq = max(self._notes_seq, event.seq)
        if self._recap_pending and self._notes_seq >= self._transcript_seq:
            return [CancelTimer(Timer.RECAP_WAIT), *self._speak_recap()]

        expected = self._expecting_update_from
        if expected is None or event.seq < expected:
            return []  # nothing was asked of us: changes are saved silently
        self._expecting_update_from = None
        line = compose_changes(event.changes, event.promises, zone=self._config.zone)
        if line and self._practice is _Practice.TRY_CORRECTION:
            self._practice = _Practice.ASK_CALLBACK
            line = f"{line} {scripts.PRACTICE_CALLBACK_QUESTION}"
        if line and self.state in (State.AWAITING_REPLY, State.RECAPPING):
            self._close_after_update = False
            if self._speech is not None:
                self._queued_speech = line  # say it once the current line has played
                return []
            self.state = State.RECAPPING
            return [CancelTimer(Timer.REPLY_WINDOW), self._say(line, _Speech.CORRECTION)]
        return self._after_update()

    def _notes_failed(self) -> list[Effect]:
        if self._recap_pending:
            self._recap_pending = False
            if any(p.is_open for p in self._promises):
                return [CancelTimer(Timer.RECAP_WAIT), *self._speak_recap()]
            return [
                CancelTimer(Timer.RECAP_WAIT),
                self._say(scripts.NOTES_TROUBLE, _Speech.NOTHING),
            ]
        self._expecting_update_from = None
        return self._after_update()

    def _after_update(self) -> list[Effect]:
        if self._close_after_update and self.state is State.AWAITING_REPLY:
            self._close_after_update = False
            self.state = State.LISTENING
        return []

    # ---- practice ----------------------------------------------------------------------------

    def _start_practice(self) -> list[Effect]:
        self.state = State.PRACTICE
        self._practice = _Practice.INTRO
        return [
            CancelTimer(Timer.MERGE_REMINDER),
            MarkPractice(),
            self._say(scripts.PRACTICE_INTRO, _Speech.PRACTICE_INTRO),
        ]

    def _practice_rep(self) -> list[Effect]:
        # We never hear our own speech as a prompt, so the rep's lines go to the transcript here.
        self._practice = _Practice.REP
        self._transcript_seq += 1
        return [
            SwitchVoice(Voice.PRACTICE_REP),
            self._say(scripts.PRACTICE_REP_LINES, _Speech.PRACTICE_REP),
            AddToTranscript(scripts.PRACTICE_REP_LINES, self._transcript_seq),
            RequestExtraction(urgent=True),
        ]

    def _practice_callback_answer(self, text: str) -> list[Effect]:
        if self._asking_time_zone:
            effects = [CancelTimer(Timer.REPLY_WINDOW), *self._time_zone_answer(text)]
            return [*effects, SchedulePracticeCallback()]  # refuses politely if still unknown
        answer = yes_no(text)
        if answer is False:
            return self._end_practice(scripts.PRACTICE_DECLINED)
        if answer is None:
            return []
        effects: list[Effect] = [CancelTimer(Timer.REPLY_WINDOW), RecordConsent(True)]
        if not self._zone_known:
            self._asking_time_zone = True
            return [*effects, self._say(scripts.ASK_TIME_ZONE, _Speech.QUESTION)]
        return [*effects, SchedulePracticeCallback()]

    def _practice_result(self, refusal: str | None) -> list[Effect]:
        if self._practice is not _Practice.ASK_CALLBACK:
            return []
        line = (
            scripts.PRACTICE_SCHEDULED if refusal is None else scripts.practice_cant_call(refusal)
        )
        return self._end_practice(line)

    def _end_practice(self, line: str) -> list[Effect]:
        self.leave_reason = LeaveReason.PRACTICE_DONE
        self.state = State.LEAVING
        return [CancelAllTimers(), self._say(line, _Speech.LEAVE)]

    # ---- leaving -----------------------------------------------------------------------------

    def _leave(self, reason: LeaveReason) -> list[Effect]:
        if self.state in (State.LEAVING, State.ENDED):
            return []
        self.leave_reason = reason
        self.state = State.LEAVING
        effects: list[Effect] = [CancelAllTimers()]
        has_notes = any(p.is_open for p in self._promises)
        if reason is LeaveReason.OBJECTION:
            self._promises = ()
            effects.append(DeleteNotes())
            line = scripts.OBJECTION
        elif reason is LeaveReason.SESSION_LIMIT:
            line = scripts.SESSION_LIMIT
        else:
            line = scripts.LEAVE_KEPT_NOTES if has_notes else scripts.LEAVE
        return [*effects, self._say(line, _Speech.LEAVE)]

    @property
    def _wake(self) -> str:
        return self._config.wake_phrases[0]
