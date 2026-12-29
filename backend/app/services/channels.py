"""How a live session speaks: the line it sends out, and who turns it into sound.

The state machines decide every word. A channel only delivers the words:
- Conversation Relay: Twilio speaks the text with its own text-to-speech.
- Gemini Live: a Gemini voice reads the text aloud over a Twilio media stream.
"""

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from app.domain.conversation import Voice
from app.integrations.twilio.relay_messages import end_message, text_message, voice_message

Send = Callable[[dict[str, Any]], Awaitable[None]]


class SpeechChannel(Protocol):
    @property
    def reports_playback(self) -> bool:
        """True when the channel says exactly when each line has finished playing."""
        ...

    async def say(self, text: str, speech_id: int) -> None: ...

    async def set_voice(self, voice: Voice) -> None: ...

    async def hang_up(self, reason: str) -> None:
        """End our leg only. Everyone else stays on the call."""
        ...


class RelayChannel:
    """Conversation Relay: one JSON message per line, and `end` to leave."""

    reports_playback = False  # [VERIFY] milestone 0: use tokens-played events once known

    def __init__(self, send: Send, voice_ids: dict[Voice, str | None] | None = None) -> None:
        self._send = send
        self._voice_ids = voice_ids or {}

    async def say(self, text: str, speech_id: int) -> None:
        await self._send(text_message(text))

    async def set_voice(self, voice: Voice) -> None:
        voice_id = self._voice_ids.get(voice)
        if voice_id:
            await self._send(voice_message(voice_id))

    async def hang_up(self, reason: str) -> None:
        await self._send(end_message(reason))
