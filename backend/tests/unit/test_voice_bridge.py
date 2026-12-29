"""The bridge between a Twilio media stream and a Gemini voice."""

import base64

import numpy as np
import pytest

from app.integrations.audio import pcm16_to_ulaw
from app.integrations.gemini.live import AudioOut, HeardText, Interrupted, SpokeText, TurnComplete
from app.services.voice_bridge import MediaBridge
from tests.fakes import FakeVoiceAgent

pytestmark = pytest.mark.anyio


def frame(ms: int = 20) -> str:
    silence = np.zeros(8 * ms, dtype="<i2").tobytes()
    return base64.b64encode(pcm16_to_ulaw(silence)).decode()


def bridge(
    agent: FakeVoiceAgent, *, heard_as: str | None = "you"
) -> tuple[MediaBridge, list[dict[str, object]], list[tuple[str, str]]]:
    sent: list[dict[str, object]] = []
    captions: list[tuple[str, str]] = []

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    media = MediaBridge(
        agent=agent,
        stream_sid="MZ1",
        send=send,
        caption=lambda who, text: captions.append((who, text)),
        spoke_as="company",
        heard_as=heard_as,
    )
    return media, sent, captions


async def test_caller_audio_goes_to_gemini_in_100_ms_batches_at_8_khz() -> None:
    agent = FakeVoiceAgent()
    media, _, _ = bridge(agent)
    for _ in range(4):
        assert await media.from_twilio(
            {"event": "media", "media": {"track": "inbound", "payload": frame()}}
        )
    assert agent.audio == []  # 80 ms is not a batch yet
    await media.from_twilio({"event": "media", "media": {"payload": frame()}})
    ((pcm, rate),) = agent.audio
    assert rate == 8000 and len(pcm) == 1600  # 100 ms of 16-bit samples


async def test_stop_ends_the_stream() -> None:
    media, _, _ = bridge(FakeVoiceAgent())
    assert await media.from_twilio({"event": "mark", "mark": {"name": "x"}})
    assert not await media.from_twilio({"event": "stop"})


async def test_gemini_speech_goes_to_twilio_as_8_khz_mulaw() -> None:
    speech = (8000 * np.sin(np.arange(2400) / 10)).astype("<i2").tobytes()  # 100 ms at 24 kHz
    agent = FakeVoiceAgent([AudioOut(speech), None])
    media, sent, _ = bridge(agent)
    await media.pump()
    (message,) = sent
    assert message["event"] == "media" and message["streamSid"] == "MZ1"
    payload = base64.b64decode(message["media"]["payload"])  # type: ignore[index]
    assert len(payload) == 800  # 100 ms at 8 kHz, one byte a sample


async def test_interruption_clears_what_twilio_has_queued() -> None:
    agent = FakeVoiceAgent([Interrupted(), None])
    media, sent, _ = bridge(agent)
    await media.pump()
    assert sent == [{"event": "clear", "streamSid": "MZ1"}]


async def test_transcripts_become_whole_caption_lines() -> None:
    agent = FakeVoiceAgent(
        [
            HeardText("When will ", False),
            HeardText("I get the money?", True),
            SpokeText("We'll refund ", False),
            SpokeText("you by Friday.", False),
            TurnComplete(),
            None,
        ]
    )
    media, _, captions = bridge(agent)
    await media.pump()
    assert captions == [
        ("you", "When will I get the money?"),
        ("company", "We'll refund you by Friday."),
    ]


async def test_what_the_voice_heard_is_hidden_when_not_wanted() -> None:
    agent = FakeVoiceAgent([HeardText("hello", True), SpokeText("Hi there.", True), None])
    media, _, captions = bridge(agent, heard_as=None)
    await media.pump()
    assert captions == [("company", "Hi there.")]
