"""The witness's Gemini voice: what reaches the call, and when a line counts as played."""

import asyncio
from contextlib import AsyncExitStack
from typing import Any

import pytest

from app.domain.conversation import Voice
from app.domain.persona import Role, listener_persona, witness_voice_persona
from app.integrations.gemini.live import AudioOut, SpokeText, TurnComplete, live_config
from app.services.gemini_channel import GeminiChannel, comparable, drifted
from tests.fakes import FakeVoices

pytestmark = pytest.mark.anyio

LINE = "Changed. The reference is four seven nine two."


def test_comparable_reads_digits_either_way() -> None:
    assert comparable("Reference four seven nine two.") == comparable("reference 4792")


def test_drift_is_judged_once_enough_has_been_said() -> None:
    template = comparable(LINE)
    assert not drifted(template, "Changed.")
    assert not drifted(template, "Changed. The reference is 4792.")
    assert drifted(template, "Sure! I have updated your booking for you, all done")
    assert drifted(template, LINE + " Is there anything else I can help you with today?")


def test_personas_keep_the_witness_honest() -> None:
    voice = witness_voice_persona("Fola")
    assert voice.role is Role.WITNESS_VOICE and "word for word" in voice.instructions
    listener = listener_persona(("hey marigold",))
    assert listener.role is Role.LISTENER and listener.vocabulary == ("hey marigold",)
    assert "never speak" in listener.instructions.lower()


def test_session_settings_per_role() -> None:
    voice = live_config(witness_voice_persona("Fola"))
    assert voice.output_audio_transcription is not None
    assert voice.input_audio_transcription is None  # it never hears the call
    assert voice.realtime_input_config is not None
    assert str(voice.realtime_input_config.activity_handling).endswith("NO_INTERRUPTION")
    listener = live_config(listener_persona(("hey marigold",)))
    assert listener.input_audio_transcription is not None
    assert listener.input_audio_transcription.custom_vocabulary == ["hey marigold"]
    assert listener.speech_config is None


class Recorder:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.played: list[int] = []
        self.closed = 0

    async def send(self, message: dict[str, Any]) -> None:
        self.sent.append(message)

    async def on_played(self, speech_id: int) -> None:
        self.played.append(speech_id)

    async def close(self) -> None:
        self.closed += 1

    def events(self) -> list[str]:
        return [m["event"] for m in self.sent]


async def channel(voices: FakeVoices, stack: AsyncExitStack, recorder: Recorder) -> GeminiChannel:
    opened = GeminiChannel(
        voices=voices,
        voice_names={Voice.WITNESS: "Fola", Voice.PRACTICE_REP: "Kore"},
        stack=stack,
        send=recorder.send,
        stream_sid="MZ1",
        played=recorder.on_played,
        close=recorder.close,
    )
    await opened.open()
    return opened


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def test_a_requested_line_plays_and_is_marked() -> None:
    voices, recorder = FakeVoices(), Recorder()
    async with AsyncExitStack() as stack:
        witness = await channel(voices, stack, recorder)
        await witness.say(LINE, 3)
        await settle()
        assert voices.agents[0].texts == [f"SAY: {LINE}"]
        assert recorder.events() == ["media", "mark"]
        assert recorder.sent[-1]["mark"] == {"name": "3"}
        assert recorder.played == []  # not until Twilio echoes the mark
        await witness.on_mark("3")
        assert recorder.played == [3]
        await witness.shutdown()


async def test_audio_nobody_asked_for_never_reaches_the_call() -> None:
    voices, recorder = FakeVoices(), Recorder()
    async with AsyncExitStack() as stack:
        witness = await channel(voices, stack, recorder)
        voices.agents[0].emit(AudioOut(b"\x00\x00" * 2400))
        voices.agents[0].emit(SpokeText("Hello there, how can I help?", True))
        voices.agents[0].emit(TurnComplete())
        await settle()
        assert recorder.sent == []
        await witness.shutdown()


async def test_a_line_that_drifts_from_the_template_is_cut_off() -> None:
    voices, recorder = FakeVoices(), Recorder()
    async with AsyncExitStack() as stack:
        witness = await channel(voices, stack, recorder)
        agent = voices.agents[0]
        agent._on_text = None  # this time the voice makes something up
        await witness.say(LINE, 4)
        agent.emit(AudioOut(b"\x00\x00" * 2400))
        agent.emit(SpokeText("Sure! I have updated your booking for you, all done", False))
        agent.emit(AudioOut(b"\x00\x00" * 2400))
        agent.emit(TurnComplete())
        await settle()
        assert recorder.events() == ["media", "clear", "mark"]  # the rest never plays
        await witness.shutdown()


async def test_a_keypress_clears_what_is_playing() -> None:
    voices, recorder = FakeVoices(), Recorder()
    async with AsyncExitStack() as stack:
        witness = await channel(voices, stack, recorder)
        agent = voices.agents[0]
        agent._on_text = None
        await witness.say(LINE, 5)
        assert witness.speaking
        await witness.clear()
        agent.emit(AudioOut(b"\x00\x00" * 2400))
        agent.emit(TurnComplete())
        await settle()
        assert recorder.events() == ["clear", "mark"]
        assert not witness.speaking
        await witness.shutdown()


async def test_practice_rep_lines_use_a_second_voice() -> None:
    voices, recorder = FakeVoices(), Recorder()
    async with AsyncExitStack() as stack:
        witness = await channel(voices, stack, recorder)
        await witness.set_voice(Voice.PRACTICE_REP)
        await witness.say("We'll email you by noon tomorrow.", 6)
        await settle()
        assert [p.voice for p in voices.personas] == ["Fola", "Kore"]  # type: ignore[attr-defined]
        assert voices.agents[1].texts == ["SAY: We'll email you by noon tomorrow."]
        await witness.shutdown()


async def test_hanging_up_closes_the_stream_once() -> None:
    voices, recorder = FakeVoices(), Recorder()
    async with AsyncExitStack() as stack:
        witness = await channel(voices, stack, recorder)
        await witness.hang_up("objection")
        await witness.hang_up("objection")
        assert recorder.closed == 1
        await witness.shutdown()
