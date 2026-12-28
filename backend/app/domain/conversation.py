"""Events and effects shared by the call state machines.

A state machine takes an event and returns effects; it never performs I/O. The service layer turns
Conversation Relay messages and timers into events and carries out the effects.
"""

from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from enum import StrEnum

from app.domain.commands import words


class SessionKind(StrEnum):
    WITNESS = "witness"
    PRACTICE = "practice"
    FOLLOWUP = "followup"


class Timer(StrEnum):
    MERGE_REMINDER = "merge_reminder"
    COMMAND_WAIT = "command_wait"
    RECAP_WAIT = "recap_wait"
    REPLY_WINDOW = "reply_window"
    ANSWER_TIMEOUT = "answer_timeout"
    SESSION_LIMIT = "session_limit"


class Voice(StrEnum):
    WITNESS = "witness"
    PRACTICE_REP = "practice_rep"


# ---- events --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Heard:
    """A speech prompt. `final` is False for partial prompts, which may repeat."""

    text: str
    final: bool
    at: datetime


@dataclass(frozen=True, slots=True)
class KeyPressed:
    digit: str


@dataclass(frozen=True, slots=True)
class SpeechFinished:
    speech_id: int


@dataclass(frozen=True, slots=True)
class Interrupted:
    """A keypress stopped our speech."""


@dataclass(frozen=True, slots=True)
class TimerFired:
    timer: Timer


@dataclass(frozen=True, slots=True)
class HungUp:
    """The call ended without us sending `end`."""


# ---- effects -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Say:
    text: str
    speech_id: int


@dataclass(frozen=True, slots=True)
class SwitchVoice:
    voice: Voice


@dataclass(frozen=True, slots=True)
class StartTimer:
    timer: Timer
    seconds: float


@dataclass(frozen=True, slots=True)
class CancelTimer:
    timer: Timer


@dataclass(frozen=True, slots=True)
class CancelAllTimers:
    pass


@dataclass(frozen=True, slots=True)
class EndCall:
    reason: str


class EchoFilter:
    """Spot our own voice coming back as a prompt while we are speaking.

    Twilio's echo filtering should catch most of it; this is a second line of defence so the wake
    phrase in the greeting can never start the agent.
    """

    _GRACE_SECONDS = 1.5

    def __init__(self) -> None:
        self._spoken: list[str] = []
        self._until = 0.0

    def spoke(self, text: str, *, now: float, until: float) -> None:
        self._spoken = words(text)
        self._until = max(until, now)

    def is_echo(self, text: str, *, now: float) -> bool:
        if now > self._until + self._GRACE_SECONDS:
            return False
        heard = words(text)
        if len(heard) < 3:
            return False
        match = SequenceMatcher(None, heard, self._spoken, autojunk=False)
        longest = match.find_longest_match(0, len(heard), 0, len(self._spoken)).size
        return longest >= max(3, int(0.6 * len(heard)))
