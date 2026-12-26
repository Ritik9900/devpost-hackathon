"""Milestone 0 merged-call spike: one Conversation Relay session.

It logs what Twilio sends (never the words) and speaks only on the wake phrase, an objection or a
keypress. Milestone 1 replaces this with the full state machine in app/domain/session.py and
app/services/call_session.py.

States used here: WAITING_FOR_MERGE -> ANNOUNCING -> LISTENING, and LEAVING -> ENDED.
"""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from difflib import SequenceMatcher
from typing import Any

from app.domain import scripts
from app.domain.commands import Command, find_wake, parse_command, words
from app.domain.objection import is_objection
from app.observability.log import log_event, now_ms

Outbound = dict[str, Any]
Send = Callable[[Outbound], Awaitable[None]]

WAITING_FOR_MERGE = "WAITING_FOR_MERGE"
ANNOUNCING = "ANNOUNCING"
LISTENING = "LISTENING"
LEAVING = "LEAVING"
ENDED = "ENDED"


def estimate_speech_seconds(text: str) -> float:
    """AGENTS.md 7.4 fallback: 2.5 words per second plus one second."""
    return len(words(text)) / 2.5 + 1.0


class SpikeSession:
    def __init__(
        self,
        *,
        session_id: str,
        call_sid: str,
        wake_phrases: Sequence[str],
        greeting: str,
        max_session_seconds: float,
        recap_wait_seconds: float = 0.7,
        speech_seconds: Callable[[str], float] = estimate_speech_seconds,
    ) -> None:
        self.session_id = session_id
        self.call_sid = call_sid
        self.state = WAITING_FOR_MERGE
        self._wake_phrases = tuple(wake_phrases)
        self._recap_wait = recap_wait_seconds
        self._speech_seconds = speech_seconds
        self._max_session_seconds = max_session_seconds
        self._send: Send | None = None
        self._acted_this_turn = False
        self._pending_wake: asyncio.Task[None] | None = None
        self._timers: set[asyncio.Task[None]] = set()
        # Our own recent speech, used only to spot echo. Twilio speaks the greeting itself.
        self._spoken_words: list[str] = words(greeting)
        self._speaking_until = time.monotonic() + speech_seconds(greeting)

    # ---- lifecycle -------------------------------------------------------------------------

    def attach(self, send: Send) -> None:
        first = self._send is None
        self._send = send
        if first:
            self._spawn(self._session_limit())

    def detach(self) -> None:
        self._send = None

    def close(self) -> None:
        for task in [*self._timers, self._pending_wake]:
            if task is not None:
                task.cancel()
        self._timers.clear()
        self._pending_wake = None
        self.state = ENDED

    # ---- inbound ---------------------------------------------------------------------------

    async def handle(self, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == "prompt":
            await self._on_prompt(message)
        elif kind == "dtmf":
            await self._on_dtmf(str(message.get("digit", "")))
        elif kind == "interrupt":
            self._log(
                "interrupt",
                duration_ms=message.get("durationUntilInterruptMs"),
            )
        elif kind == "info":
            # [VERIFY] milestone 0: record the shape of speaker and tokens-played events.
            value = message.get("value")
            keys = sorted(message)
            if isinstance(value, dict):
                keys += [f"value.{k}" for k in sorted(value)]
            self._log("info", info_name=str(message.get("name", "")), keys=keys)
        elif kind == "error":
            self._log("relay_error", description=str(message.get("description", "")))
        else:
            self._log("unknown_message", keys=sorted(message))

    async def _on_prompt(self, message: dict[str, Any]) -> None:
        received = now_ms()
        text = str(message.get("voicePrompt") or "")
        last = bool(message.get("last", True))
        echo = self._looks_like_echo(text)
        self._log("prompt", last=last, word_count=len(words(text)), echo_suspected=echo)

        if self.state in (LEAVING, ENDED):
            return
        if echo:
            # Our own voice coming back. Do not let the greeting's wake phrase start us.
            return
        if is_objection(text):
            await self._leave("objection")
            return

        if not self._acted_this_turn:
            after = find_wake(text, self._wake_phrases)
            if after is not None:
                command = parse_command(after)
                if command is not None:
                    self._acted_this_turn = True
                    await self._act(command, received)
                elif last:
                    self._acted_this_turn = True
                    await self._act(Command.RECAP, received)
                else:
                    self._wait_for_command(received)
        if last:
            self._cancel_pending_wake()
            self._acted_this_turn = False

    async def _on_dtmf(self, digit: str) -> None:
        self._log("dtmf", digit=digit)
        if self.state in (LEAVING, ENDED):
            return
        if digit == "1":
            await self._act(Command.START, now_ms())
        elif digit == "9":
            await self._leave("dtmf")

    # ---- behaviour -------------------------------------------------------------------------

    def _wait_for_command(self, received: float) -> None:
        """Wake phrase heard but no command yet: the rest may still be arriving as partials."""
        self._cancel_pending_wake()

        async def fire() -> None:
            await asyncio.sleep(self._recap_wait)
            self._pending_wake = None
            if not self._acted_this_turn and self.state not in (LEAVING, ENDED):
                self._acted_this_turn = True
                await self._act(Command.RECAP, received)

        self._pending_wake = asyncio.create_task(fire())

    def _cancel_pending_wake(self) -> None:
        if self._pending_wake is not None and self._pending_wake is not asyncio.current_task():
            self._pending_wake.cancel()
        self._pending_wake = None

    async def _act(self, command: Command, received: float) -> None:
        self._cancel_pending_wake()
        if command is Command.LEAVE:
            await self._leave("command")
            return

        reply: str | None = None
        if self.state == WAITING_FOR_MERGE:
            # Before the announcement only the start command counts (AGENTS.md 4.1).
            if command is Command.START:
                reply = scripts.ANNOUNCEMENT
                self._set_state(ANNOUNCING)
                self._spawn(self._finish_announcing(self._speech_seconds(reply)))
        elif self.state == LISTENING and command is not Command.START:
            # Milestone 0 has no extraction, so every recap is honestly empty.
            reply = scripts.NOTHING_FOUND

        if reply is None:
            self._log("wake_ignored", command=command.value)
            return
        await self._say(reply)
        self._log("wake", command=command.value, latency_ms=round(now_ms() - received, 1))

    async def _finish_announcing(self, seconds: float) -> None:
        # [VERIFY] replace this estimate with the tokens-played event once its shape is known.
        await asyncio.sleep(seconds)
        if self.state == ANNOUNCING:
            self._set_state(LISTENING)

    async def _leave(self, reason: str) -> None:
        if self.state in (LEAVING, ENDED):
            return
        self._cancel_pending_wake()
        self._set_state(LEAVING)
        line = scripts.SESSION_LIMIT if reason == "session_limit" else scripts.OBJECTION
        await self._say(line)
        self._log("leaving", reason=reason)
        self._spawn(self._end_after(self._speech_seconds(line), reason))

    async def _end_after(self, seconds: float, reason: str) -> None:
        # Sending end straight away may cut the sentence off, so wait for it to play.
        # [VERIFY] milestone 0: whether Twilio finishes queued speech before acting on end.
        await asyncio.sleep(seconds)
        await self._emit({"type": "end", "handoffData": json.dumps({"reason": reason})})
        self._set_state(ENDED)

    async def _session_limit(self) -> None:
        await asyncio.sleep(self._max_session_seconds)
        await self._leave("session_limit")

    # ---- outbound --------------------------------------------------------------------------

    async def _say(self, text: str) -> None:
        self._spoken_words = words(text)
        self._speaking_until = time.monotonic() + self._speech_seconds(text)
        await self._emit({"type": "text", "token": text, "last": True})

    async def _emit(self, message: Outbound) -> None:
        if self._send is None:
            self._log("send_dropped", reason="detached")
            return
        await self._send(message)

    # ---- helpers ---------------------------------------------------------------------------

    def _looks_like_echo(self, text: str) -> bool:
        """True when the prompt repeats our own recent speech while it is still playing."""
        if time.monotonic() > self._speaking_until + 1.5:
            return False
        heard = words(text)
        if len(heard) < 3:
            return False
        match = SequenceMatcher(None, heard, self._spoken_words, autojunk=False)
        longest = match.find_longest_match(0, len(heard), 0, len(self._spoken_words)).size
        return longest >= max(3, int(0.6 * len(heard)))

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro)
        self._timers.add(task)
        task.add_done_callback(self._timers.discard)

    def _set_state(self, state: str) -> None:
        self.state = state
        self._log("state")

    def _log(self, event: str, **fields: Any) -> None:
        log_event(
            event,
            session_id=self.session_id,
            call_sid=self.call_sid,
            state=self.state,
            **fields,
        )
