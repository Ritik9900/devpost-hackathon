"""The runtime for one live call session, whichever voice carries it.

It turns what is heard, keypresses and timers into state machine events, and carries out the
effects the machine returns. Every event goes through one lock, so the receive loop, timers and
background extraction never interleave inside the machine. Effects that lead to a further event
(a database check, for example) run in the background and dispatch that event afterwards.

Speech goes out through a `SpeechChannel` (Conversation Relay or Gemini Live). When the channel
cannot say when a line finished playing, the end is estimated from its length.
"""

import asyncio
import contextlib
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.commands import words
from app.domain.conversation import (
    CancelAllTimers,
    CancelTimer,
    EchoFilter,
    EndCall,
    Heard,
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
from app.domain.promise import Promise
from app.domain.speech import estimate_seconds
from app.integrations.twilio.relay_messages import (
    Dtmf,
    Info,
    Interrupt,
    Prompt,
    RelayError,
    Setup,
    Unknown,
    parse_inbound,
)
from app.observability.log import log_event, now_ms
from app.services.channels import SpeechChannel
from app.services.clock import Monotonic, WallClock, monotonic, utc_now

Send = Callable[[dict[str, Any]], Awaitable[None]]
Finalize = Callable[[str], Coroutine[Any, Any, None]]


@dataclass(frozen=True, slots=True)
class Voices:
    witness: str | None
    practice_rep: str | None


class SessionObserver:
    """Hears what a live session does, for live views. Every method does nothing by default.

    Observers of real calls must not pass on what was said; only test-call observers do.
    """

    def spoke(self, text: str) -> None:
        """The agent sent this line to be spoken."""

    def state(self, state: str) -> None:
        """The state machine moved to `state`."""

    def notes(self, promises: Sequence[Promise]) -> None:
        """Extraction saved a new list of promises."""

    def read_back(self) -> None:
        """A recap finished playing."""

    def ended(self, reason: str) -> None:
        """The session is over."""


class ObserverGroup(SessionObserver):
    def __init__(self, *observers: SessionObserver) -> None:
        self._observers = observers

    def spoke(self, text: str) -> None:
        for observer in self._observers:
            observer.spoke(text)

    def state(self, state: str) -> None:
        for observer in self._observers:
            observer.state(state)

    def notes(self, promises: Sequence[Promise]) -> None:
        for observer in self._observers:
            observer.notes(promises)

    def read_back(self) -> None:
        for observer in self._observers:
            observer.read_back()

    def ended(self, reason: str) -> None:
        for observer in self._observers:
            observer.ended(reason)


@dataclass(frozen=True, slots=True)
class SessionContext:
    """What every live session needs from its surroundings."""

    session_id: str
    call_sid: str
    greeting: str  # spoken by Twilio as the welcome greeting
    voices: Voices
    finalize: Finalize
    ticks: Monotonic = monotonic
    clock: WallClock = utc_now
    speech_seconds: Callable[[str], float] = estimate_seconds
    observer: SessionObserver = field(default_factory=SessionObserver)


class LiveSession(ABC):
    def __init__(self, context: SessionContext) -> None:
        self.session_id = context.session_id
        self.call_sid = context.call_sid
        self._finalize = context.finalize
        self._ticks = ticks = context.ticks
        self._clock = context.clock
        self._speech_seconds = speech_seconds = context.speech_seconds
        self.observer = context.observer
        greeting = context.greeting
        # Conversation Relay plays it as the welcome greeting; a Gemini channel says it.
        self.greeting = greeting
        self._channel: SpeechChannel | None = None
        self._lock = asyncio.Lock()
        self._timers: dict[Timer, asyncio.Task[None]] = {}
        self._speech_tasks: set[asyncio.Task[None]] = set()
        self._background: set[asyncio.Task[None]] = set()
        self._closed = False
        self._reaction_started_ms: float | None = None
        # Twilio speaks the greeting itself: count it as our speech for echo detection.
        now = ticks()
        self._speaking_until = now + speech_seconds(greeting)
        self._echo = EchoFilter()
        self._echo.spoke(greeting, now=now, until=self._speaking_until)

    # ---- for subclasses ------------------------------------------------------------------------

    @property
    @abstractmethod
    def state_name(self) -> str: ...

    @abstractmethod
    def _start_effects(self) -> list[Any]: ...

    @abstractmethod
    def _machine_handle(self, event: Any) -> list[Any]: ...

    @abstractmethod
    async def _run_specific(self, effect: Any) -> None: ...

    async def _state_changed(self, before: str) -> None:  # noqa: B027  (optional hook)
        """Called after an event changed the state."""

    async def _on_close(self) -> None:  # noqa: B027  (optional hook)
        """Release resources when the session is closed."""

    # ---- lifecycle -----------------------------------------------------------------------------

    def attach(self, channel: SpeechChannel) -> None:
        self._channel = channel

    def detach(self) -> None:
        self._channel = None

    @property
    def attached(self) -> bool:
        return self._channel is not None

    @property
    def greeting_voice(self) -> Voice:
        return Voice.WITNESS

    @property
    def has_pending_work(self) -> bool:
        """True while speech, timers that follow speech, or background work is in flight."""
        return any(not task.done() for task in (*self._speech_tasks, *self._background))

    async def start(self) -> None:
        async with self._lock:
            for effect in self._start_effects():
                await self._run(effect)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        current = asyncio.current_task()
        for task in [*self._timers.values(), *self._speech_tasks, *self._background]:
            if task is not current:
                task.cancel()
        self._timers.clear()
        self._speech_tasks.clear()
        await self._on_close()

    # ---- inbound ---------------------------------------------------------------------------------

    async def heard(self, text: str, *, final: bool) -> None:
        """Speech from the call, as transcribed. Our own voice coming back is dropped."""
        received = now_ms()
        echo = self._echo.is_echo(text, now=self._ticks())
        self._log("prompt", last=final, word_count=len(words(text)), echo_suspected=echo)
        if not echo:
            await self.dispatch(Heard(text, final=final, at=self._clock()), received)

    async def pressed(self, digit: str) -> None:
        received = now_ms()
        self._log("dtmf", digit=digit)
        await self.dispatch(KeyPressed(digit), received)

    async def interrupted(self) -> None:
        """A keypress stopped our speech."""
        self._speaking_until = self._ticks()
        self._cancel_speech_tasks()
        await self.dispatch(Interrupted())

    async def speech_played(self, speech_id: int) -> None:
        """The channel reports that a line has finished playing."""
        await self.dispatch(SpeechFinished(speech_id))

    async def handle_raw(self, raw: str) -> None:
        """One Conversation Relay message."""
        message = parse_inbound(raw)
        match message:
            case Prompt(text=text, last=last):
                await self.heard(text, final=last)
            case Dtmf(digit=digit):
                await self.pressed(digit)
            case Interrupt(duration_ms=duration):
                self._log("interrupt", duration_ms=duration)
                await self.interrupted()
            case Info(name=name, keys=keys):
                self._log("info", info_name=name, keys=list(keys))
            case RelayError(description=description):
                self._log("relay_error", description=description)
            case Setup():
                self._log("unexpected_setup")
            case Unknown(keys=keys):
                self._log("unknown_message", keys=list(keys))

    async def dispatch(self, event: Any, received_ms: float | None = None) -> None:
        """Handle one event. `received_ms` marks speech or a keypress, to measure reply latency."""
        async with self._lock:
            if self._closed:
                return
            before = self.state_name
            self._reaction_started_ms = received_ms
            try:
                for effect in self._machine_handle(event):
                    await self._run(effect)
            finally:
                self._reaction_started_ms = None
            if self.state_name != before:
                self._log("state")
                self.observer.state(self.state_name)
                await self._state_changed(before)

    # ---- effects ---------------------------------------------------------------------------------

    async def _run(self, effect: Any) -> None:
        match effect:
            case Say(text=text, speech_id=speech_id):
                await self._say(text, speech_id)
            case SwitchVoice(voice=voice):
                if self._channel is not None:
                    await self._channel.set_voice(voice)
            case StartTimer(timer=timer, seconds=seconds):
                self._start_timer(timer, seconds)
            case CancelTimer(timer=timer):
                self._cancel_timer(timer)
            case CancelAllTimers():
                for timer in list(self._timers):
                    self._cancel_timer(timer)
            case EndCall(reason=reason):
                self._log("leaving", reason=reason)
                if self._channel is not None:
                    await self._channel.hang_up(reason)
                self.spawn(self._finalize(reason))
            case _:
                await self._run_specific(effect)

    async def _say(self, text: str, speech_id: int) -> None:
        now = self._ticks()
        start = max(now, self._speaking_until)
        self._speaking_until = start + self._speech_seconds(text)
        self._echo.spoke(text, now=now, until=self._speaking_until)
        self.observer.spoke(text)
        channel = self._channel
        if channel is None:
            self._log("send_dropped", reason="detached")
            return
        await channel.say(text, speech_id)
        if self._reaction_started_ms is not None:
            # Time from the prompt arriving to our first text going out (target: under 300 ms).
            self._log("reply", latency_ms=round(now_ms() - self._reaction_started_ms, 1))
            self._reaction_started_ms = None
        if channel.reports_playback:
            return  # the channel calls `speech_played` when the line has played
        delay = self._speaking_until - now
        task = asyncio.create_task(self._finish_speech(speech_id, delay))
        self._speech_tasks.add(task)
        task.add_done_callback(self._speech_tasks.discard)

    async def _finish_speech(self, speech_id: int, delay: float) -> None:
        await asyncio.sleep(delay)
        await self.dispatch(SpeechFinished(speech_id))

    def _cancel_speech_tasks(self) -> None:
        current = asyncio.current_task()
        for task in list(self._speech_tasks):
            if task is not current:
                task.cancel()

    def _start_timer(self, timer: Timer, seconds: float) -> None:
        self._cancel_timer(timer)
        self._timers[timer] = asyncio.create_task(self._fire(timer, seconds))

    def _cancel_timer(self, timer: Timer) -> None:
        task = self._timers.pop(timer, None)
        if task is not None and task is not asyncio.current_task():
            task.cancel()

    async def _fire(self, timer: Timer, seconds: float) -> None:
        await asyncio.sleep(seconds)
        if self._timers.get(timer) is asyncio.current_task():
            del self._timers[timer]
        await self.dispatch(TimerFired(timer))

    def spawn(self, work: Coroutine[Any, Any, None]) -> None:
        """Run follow-up work outside the lock, keeping a reference so it is not collected."""
        task = asyncio.create_task(self._guard(work))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _guard(self, work: Coroutine[Any, Any, None]) -> None:
        try:
            await work
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._log("background_failed", error=type(error).__name__)

    async def drain(self) -> None:
        """Wait for background work to finish (tests and shutdown)."""
        while self._background:
            with contextlib.suppress(Exception):
                await asyncio.gather(*list(self._background), return_exceptions=True)

    def _log(self, event: str, **fields: Any) -> None:
        log_event(
            event,
            session_id=self.session_id,
            call_sid=self.call_sid,
            state=self.state_name,
            **fields,
        )
