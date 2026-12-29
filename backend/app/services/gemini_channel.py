"""The witness speaks through a Gemini Live voice over a Twilio media stream.

The state machine still decides every word and every silence. Gemini only reads the lines out,
and the bridge enforces that in code rather than trusting the model:

- Silent by default: audio reaches the call only while a line the machine asked for is playing.
  Anything Gemini says on its own is dropped.
- Templates, never invention: Gemini's speech is transcribed, and a line that drifts from the
  template is cut off at once (product rule 5).
- Exact timing: after each line a Twilio `mark` is queued. Twilio echoes it when the line has
  finished playing, and only then does the machine move on.
"""

import asyncio
import base64
import contextlib
import re
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from app.domain.conversation import Voice
from app.domain.persona import WITNESS_SAY_PREFIX, witness_voice_persona
from app.integrations.audio import GEMINI_OUTPUT_RATE, TWILIO_RATE, Downsampler, pcm16_to_ulaw
from app.integrations.gemini.live import (
    AudioOut,
    SpokeText,
    TurnComplete,
    VoiceAgent,
    VoiceAgents,
)
from app.observability.log import log_event

SendToTwilio = Callable[[dict[str, Any]], Awaitable[None]]
Played = Callable[[int], Awaitable[None]]
Close = Callable[[], Awaitable[None]]

# How far the spoken words may drift from the template before the line is cut off.
CHECK_AFTER_CHARS = 24
MIN_SIMILARITY = 0.75
MAX_EXTRA_CHARS = 20

_DIGITS = {
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}


def comparable(text: str) -> str:
    """Letters and digits only, digit words as digits: "Reference four 7" -> "reference47"."""
    tokens = re.findall(r"[a-z]+|\d", text.lower())
    return "".join(_DIGITS.get(token, token) for token in tokens)


def drifted(template: str, spoken: str) -> bool:
    """True when the speech so far is not the template, read out."""
    said = comparable(spoken)
    if len(said) < CHECK_AFTER_CHARS:
        return False
    if len(said) > len(template) + MAX_EXTRA_CHARS:
        return True  # it is adding words
    prefix = template[: len(said)]
    return SequenceMatcher(None, said, prefix, autojunk=False).ratio() < MIN_SIMILARITY


@dataclass
class _Line:
    speech_id: int
    template: str  # comparable form
    spoken: list[str] = field(default_factory=list)
    cut: bool = False


class _Mouth:
    """One Gemini voice. Lines are read in the order they were asked for."""

    def __init__(self, agent: VoiceAgent, channel: "GeminiChannel") -> None:
        self.agent = agent
        self._channel = channel
        self._lines: deque[_Line] = deque()
        self._downsampler = Downsampler(GEMINI_OUTPUT_RATE // TWILIO_RATE)

    @property
    def busy(self) -> bool:
        return bool(self._lines)

    async def say(self, text: str, speech_id: int) -> None:
        self._lines.append(_Line(speech_id, comparable(text)))
        await self.agent.send_text(f"{WITNESS_SAY_PREFIX} {text}")

    def cut_all(self) -> None:
        for line in self._lines:
            line.cut = True

    async def pump(self) -> None:
        async for event in self.agent.events():
            line = self._lines[0] if self._lines else None
            match event:
                case AudioOut(pcm24k=pcm):
                    if line is None or line.cut:
                        continue  # never asked for: it does not reach the call
                    mulaw = pcm16_to_ulaw(self._downsampler.process(pcm))
                    if mulaw:
                        await self._channel.send_media(mulaw)
                case SpokeText(text=text):
                    if line is None or line.cut:
                        continue
                    line.spoken.append(text)
                    if drifted(line.template, "".join(line.spoken)):
                        line.cut = True
                        await self._channel.clear_twilio()
                        log_event("witness_voice_drifted", seq=line.speech_id)
                case TurnComplete():
                    if line is not None:
                        self._lines.popleft()
                        self._downsampler = Downsampler(GEMINI_OUTPUT_RATE // TWILIO_RATE)
                        # Twilio echoes the mark once everything before it has played.
                        await self._channel.send_mark(str(line.speech_id))


class GeminiChannel:
    reports_playback = True

    def __init__(
        self,
        *,
        voices: VoiceAgents,
        voice_names: dict[Voice, str],
        stack: AsyncExitStack,
        send: SendToTwilio,
        stream_sid: str,
        played: Played,
        close: Close,
    ) -> None:
        self._voices = voices
        self._voice_names = voice_names
        self._stack = stack
        self._send = send
        self._stream_sid = stream_sid
        self._played = played
        self._close = close
        self._mouths: dict[Voice, _Mouth] = {}
        self._pumps: list[asyncio.Task[None]] = []
        self._voice = Voice.WITNESS
        self._hung_up = False

    async def open(self) -> None:
        await self._mouth(Voice.WITNESS)

    async def _mouth(self, voice: Voice) -> _Mouth:
        mouth = self._mouths.get(voice)
        if mouth is None:
            persona = witness_voice_persona(self._voice_names[voice])
            agent = await self._stack.enter_async_context(self._voices.connect(persona))
            mouth = _Mouth(agent, self)
            self._mouths[voice] = mouth
            self._pumps.append(asyncio.create_task(self._run(mouth)))
        return mouth

    async def _run(self, mouth: _Mouth) -> None:
        try:
            await mouth.pump()
        except asyncio.CancelledError:
            raise
        except Exception as error:  # the voice dropped: say so in the logs, end our leg
            log_event("witness_voice_failed", error=type(error).__name__)
            await self.hang_up("voice_failed")

    @property
    def speaking(self) -> bool:
        return any(mouth.busy for mouth in self._mouths.values())

    # ---- SpeechChannel ------------------------------------------------------------------------

    async def say(self, text: str, speech_id: int) -> None:
        mouth = await self._mouth(self._voice)
        await mouth.say(text, speech_id)

    async def set_voice(self, voice: Voice) -> None:
        if voice in self._voice_names:
            self._voice = voice
            await self._mouth(voice)

    async def hang_up(self, reason: str) -> None:
        """Closing the stream ends our leg; Twilio then asks the <Connect> action URL."""
        if self._hung_up:
            return
        self._hung_up = True
        log_event("witness_stream_closing", reason=reason)
        await self._close()

    # ---- from the call ---------------------------------------------------------------------------

    async def clear(self) -> None:
        """A keypress stops the witness: drop what is queued on Twilio and what is still coming."""
        for mouth in self._mouths.values():
            mouth.cut_all()
        await self.clear_twilio()

    async def on_mark(self, name: str) -> None:
        if name.isdigit():
            await self._played(int(name))

    # ---- to Twilio -------------------------------------------------------------------------------

    async def send_media(self, mulaw: bytes) -> None:
        await self._send(
            {
                "event": "media",
                "streamSid": self._stream_sid,
                "media": {"payload": base64.b64encode(mulaw).decode()},
            }
        )

    async def send_mark(self, name: str) -> None:
        await self._send({"event": "mark", "streamSid": self._stream_sid, "mark": {"name": name}})

    async def clear_twilio(self) -> None:
        await self._send({"event": "clear", "streamSid": self._stream_sid})

    async def shutdown(self) -> None:
        current = asyncio.current_task()
        for task in self._pumps:
            if task is not current:
                task.cancel()
        for task in self._pumps:
            if task is not current:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
