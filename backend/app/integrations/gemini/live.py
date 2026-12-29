"""Gemini Live speech-to-speech sessions for the simulated people on the test numbers.

A `VoiceAgent` takes caller audio in and gives speech audio, transcripts and interruptions out.
The bridge to Twilio depends only on the protocols here, so tests use a fake agent.

Facts from the Live API docs (December 2026): input is 16-bit PCM at the rate named in the mime
type (8 kHz telephony audio is accepted), output is 16-bit PCM at 24 kHz, audio-only sessions last
up to 15 minutes, and `receive()` ends after each model turn, so it is read in a loop.
"""

from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Protocol

from google import genai
from google.genai import types

from app.domain.persona import Persona, Role

INPUT_SILENCE_MS = 700  # the docs recommend 500 to 800 ms before the model takes its turn


@dataclass(frozen=True, slots=True)
class AudioOut:
    pcm24k: bytes


@dataclass(frozen=True, slots=True)
class Interrupted:
    """Someone spoke over the model: queued audio must be dropped."""


@dataclass(frozen=True, slots=True)
class TurnComplete:
    pass


@dataclass(frozen=True, slots=True)
class HeardText:
    """A piece of the transcript of what the model heard."""

    text: str
    finished: bool


@dataclass(frozen=True, slots=True)
class SpokeText:
    """A piece of the transcript of what the model said."""

    text: str
    finished: bool


VoiceEvent = AudioOut | Interrupted | TurnComplete | HeardText | SpokeText


class VoiceAgent(Protocol):
    async def send_audio(self, pcm16: bytes, rate: int) -> None: ...

    async def send_text(self, text: str) -> None:
        """A stage direction or a typed remark, as a user turn."""
        ...

    def events(self) -> AsyncIterator[VoiceEvent]: ...


class VoiceAgents(Protocol):
    def connect(self, persona: Persona) -> AbstractAsyncContextManager[VoiceAgent]: ...


class _GeminiAgent:
    def __init__(self, session: genai.live.AsyncSession) -> None:
        self._session = session

    async def send_audio(self, pcm16: bytes, rate: int) -> None:
        await self._session.send_realtime_input(
            audio=types.Blob(data=pcm16, mime_type=f"audio/pcm;rate={rate}")
        )

    async def send_text(self, text: str) -> None:
        await self._session.send_client_content(
            turns=types.Content(role="user", parts=[types.Part(text=text)]), turn_complete=True
        )

    async def events(self) -> AsyncIterator[VoiceEvent]:
        while True:
            received = False
            async for message in self._session.receive():
                received = True
                for event in _events_from(message):
                    yield event
            if not received:  # the session closed
                return


def _events_from(message: types.LiveServerMessage) -> list[VoiceEvent]:
    content = message.server_content
    if content is None:
        return []
    events: list[VoiceEvent] = []
    if content.model_turn and content.model_turn.parts:
        for part in content.model_turn.parts:
            if part.inline_data and part.inline_data.data:
                events.append(AudioOut(part.inline_data.data))
    if content.input_transcription and content.input_transcription.text:
        heard = content.input_transcription
        events.append(HeardText(heard.text or "", bool(heard.finished)))
    if content.output_transcription and content.output_transcription.text:
        spoke = content.output_transcription
        events.append(SpokeText(spoke.text or "", bool(spoke.finished)))
    if content.interrupted:
        events.append(Interrupted())
    if content.turn_complete:
        events.append(TurnComplete())
    return events


class GeminiVoices:
    """Opens Live sessions with a prebuilt voice per persona. The model comes from settings."""

    def __init__(self, *, api_key: str, model: str) -> None:
        self._client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
        self._model = model

    @asynccontextmanager
    async def connect(self, persona: Persona) -> AsyncGenerator[VoiceAgent]:
        async with self._client.aio.live.connect(
            model=self._model, config=live_config(persona)
        ) as session:
            yield _GeminiAgent(session)


def live_config(persona: Persona) -> types.LiveConnectConfig:
    """Session settings for each kind of voice.

    - The listener only transcribes what it hears; its replies never reach the call.
    - The witness's voice hears no call audio at all: it only reads the lines it is sent, and
      its speech is transcribed so the bridge can check it said exactly those words. Callers
      talking over it do not stop it; only a keypress may (AGENTS.md 7.3).
    - A simulated person hears and speaks, and can be talked over like anyone on a call.
    """
    transcribe = types.AudioTranscriptionConfig()
    speech = types.SpeechConfig(
        language_code="en-US",
        voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=persona.voice)
        )
        if persona.voice
        else None,
    )
    detection = types.AutomaticActivityDetection(silence_duration_ms=INPUT_SILENCE_MS)
    if persona.role is Role.LISTENER:
        hints = list(persona.vocabulary) or None  # like Conversation Relay's `hints`
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=persona.instructions,
            input_audio_transcription=types.AudioTranscriptionConfig(custom_vocabulary=hints),
            realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=detection),
        )
    if persona.role is Role.WITNESS_VOICE:
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=persona.instructions,
            speech_config=speech,
            output_audio_transcription=transcribe,
            realtime_input_config=types.RealtimeInputConfig(
                activity_handling=types.ActivityHandling.NO_INTERRUPTION
            ),
        )
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=persona.instructions,
        speech_config=speech,
        input_audio_transcription=transcribe,
        output_audio_transcription=transcribe,
        realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=detection),
    )
