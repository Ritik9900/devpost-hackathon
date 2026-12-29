"""Joins one Twilio media stream to one Gemini voice (a simulated person on a test number).

Twilio sends 20 ms frames of 8 kHz mu-law. They are decoded to 16-bit PCM and sent to Gemini in
100 ms batches. Gemini's 24 kHz speech is filtered down to 8 kHz mu-law and sent back. When someone
talks over the voice, Gemini reports an interruption and the queued audio on Twilio is cleared.
Transcripts are collected into whole lines and passed on as captions; they are never stored.
"""

import base64
from collections.abc import Awaitable, Callable
from typing import Any

from app.integrations.audio import (
    GEMINI_OUTPUT_RATE,
    TWILIO_RATE,
    Downsampler,
    pcm16_to_ulaw,
    ulaw_to_pcm16,
)
from app.integrations.gemini.live import (
    AudioOut,
    HeardText,
    Interrupted,
    SpokeText,
    TurnComplete,
    VoiceAgent,
)

BATCH_BYTES = TWILIO_RATE // 10  # 100 ms of mu-law
SendToTwilio = Callable[[dict[str, Any]], Awaitable[None]]
Caption = Callable[[str, str], None]  # (who, text)


class MediaBridge:
    def __init__(
        self,
        *,
        agent: VoiceAgent,
        stream_sid: str,
        send: SendToTwilio,
        caption: Caption,
        spoke_as: str | None,
        heard_as: str | None,
    ) -> None:
        self._agent = agent
        self._stream_sid = stream_sid
        self._send = send
        self._caption = caption
        self._spoke_as = spoke_as
        self._heard_as = heard_as
        self._inbound = bytearray()
        self._downsampler = Downsampler(GEMINI_OUTPUT_RATE // TWILIO_RATE)
        self._spoke: list[str] = []
        self._heard: list[str] = []

    async def from_twilio(self, message: dict[str, Any]) -> bool:
        """Handle one Media Streams message. Returns False when the stream has stopped."""
        event = message.get("event")
        if event == "media":
            media = message.get("media") or {}
            if media.get("track", "inbound") != "inbound":
                return True
            try:
                self._inbound += base64.b64decode(media.get("payload") or "")
            except ValueError:
                return True
            if len(self._inbound) >= BATCH_BYTES:
                await self._flush_inbound()
            return True
        return event != "stop"

    async def _flush_inbound(self) -> None:
        if self._inbound:
            chunk, self._inbound = bytes(self._inbound), bytearray()
            await self._agent.send_audio(ulaw_to_pcm16(chunk), TWILIO_RATE)

    async def pump(self) -> None:
        """Send the voice's speech to Twilio until the session ends."""
        async for event in self._agent.events():
            match event:
                case AudioOut(pcm24k=pcm):
                    self._flush_heard()  # the voice has started its reply
                    mulaw = pcm16_to_ulaw(self._downsampler.process(pcm))
                    if mulaw:
                        await self._send(
                            {
                                "event": "media",
                                "streamSid": self._stream_sid,
                                "media": {"payload": base64.b64encode(mulaw).decode()},
                            }
                        )
                case Interrupted():
                    await self._send({"event": "clear", "streamSid": self._stream_sid})
                    self._downsampler = Downsampler(GEMINI_OUTPUT_RATE // TWILIO_RATE)
                    self._flush_spoke()
                case TurnComplete():
                    self._flush_spoke()
                    self._flush_heard()
                case SpokeText(text=text, finished=finished):
                    self._spoke.append(text)
                    if finished:
                        self._flush_spoke()
                case HeardText(text=text, finished=finished):
                    self._heard.append(text)
                    if finished:
                        self._flush_heard()

    def _flush_spoke(self) -> None:
        text = "".join(self._spoke).strip()
        self._spoke.clear()
        if text and self._spoke_as:
            self._caption(self._spoke_as, text)

    def _flush_heard(self) -> None:
        text = "".join(self._heard).strip()
        self._heard.clear()
        if text and self._heard_as:
            self._caption(self._heard_as, text)
