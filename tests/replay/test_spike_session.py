"""Replay message sequences through the milestone 0 session and check what it sends."""

import time
from typing import Any

import anyio
import pytest

from app.domain import scripts
from app.services import spike_session
from app.services.spike_session import LISTENING, WAITING_FOR_MERGE, SpikeSession
from tests.conftest import WAKE

pytestmark = pytest.mark.anyio


class Recorder:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def __call__(self, message: dict[str, Any]) -> None:
        self.sent.append(message)

    def texts(self) -> list[str]:
        return [m["token"] for m in self.sent if m["type"] == "text"]

    def ends(self) -> int:
        return sum(1 for m in self.sent if m["type"] == "end")


def make(recap_wait: float = 0.05) -> tuple[SpikeSession, Recorder]:
    session = SpikeSession(
        session_id="s1",
        call_sid="CA1",
        wake_phrases=(WAKE,),
        greeting="",  # nothing to echo in most tests
        max_session_seconds=3600,
        recap_wait_seconds=recap_wait,
        speech_seconds=lambda _: 0.0,
    )
    recorder = Recorder()
    session.attach(recorder)
    return session, recorder


def prompt(text: str, last: bool = True) -> dict[str, Any]:
    return {"type": "prompt", "voicePrompt": text, "lang": "en-US", "last": last}


async def start(session: SpikeSession, recorder: Recorder) -> None:
    await session.handle(prompt(f"{WAKE}, introduce yourself"))
    assert recorder.texts() == [scripts.ANNOUNCEMENT]
    await anyio.sleep(0.01)
    assert session.state == LISTENING
    recorder.sent.clear()


async def test_no_speech_without_wake_phrase() -> None:
    session, recorder = make()
    await start(session, recorder)
    lines = [
        "You'll get forty dollars back by Friday",
        "Is there anything else?",
        "Hey man, gold card",
        "Can I get a reference number",
    ]
    for line in lines:
        await session.handle(prompt(line, last=False))
        await session.handle(prompt(line, last=True))
    await anyio.sleep(0.1)
    assert recorder.sent == []
    session.close()


async def test_wake_in_ten_partials_causes_one_recap() -> None:
    session, recorder = make()
    await start(session, recorder)
    for _ in range(10):
        await session.handle(prompt(f"{WAKE} what did you get", last=False))
    await session.handle(prompt(f"{WAKE} what did you get", last=True))
    await anyio.sleep(0.1)
    assert recorder.texts() == [scripts.NOTHING_FOUND]
    session.close()


async def test_bare_wake_phrase_recaps_after_short_wait() -> None:
    session, recorder = make(recap_wait=0.05)
    await start(session, recorder)
    await session.handle(prompt(WAKE, last=False))
    assert recorder.sent == []
    await anyio.sleep(0.15)
    assert recorder.texts() == [scripts.NOTHING_FOUND]
    session.close()


async def test_partial_wake_then_command_arrives() -> None:
    session, recorder = make(recap_wait=0.5)
    await session.handle(prompt(WAKE, last=False))
    await session.handle(prompt(f"{WAKE} introduce", last=False))
    await session.handle(prompt(f"{WAKE} introduce yourself", last=True))
    await anyio.sleep(0.6)
    assert recorder.texts() == [scripts.ANNOUNCEMENT]
    session.close()


async def test_wake_in_a_new_turn_works_again() -> None:
    session, recorder = make()
    await start(session, recorder)
    await session.handle(prompt(f"{WAKE} recap"))
    await session.handle(prompt("thanks"))
    await session.handle(prompt(f"{WAKE} recap"))
    assert recorder.texts() == [scripts.NOTHING_FOUND, scripts.NOTHING_FOUND]
    session.close()


async def test_only_start_counts_before_announcement() -> None:
    session, recorder = make()
    await session.handle(prompt(f"{WAKE} what did you get"))
    await anyio.sleep(0.1)
    assert recorder.sent == []
    assert session.state == WAITING_FOR_MERGE
    session.close()


async def test_announcement_plays_once() -> None:
    session, recorder = make()
    await start(session, recorder)
    await session.handle(prompt(f"{WAKE} introduce yourself"))
    await session.handle({"type": "dtmf", "digit": "1"})
    assert recorder.sent == []
    session.close()


@pytest.mark.parametrize("when", ["waiting", "listening"])
async def test_objection_leaves(when: str) -> None:
    session, recorder = make()
    if when == "listening":
        await start(session, recorder)
    await session.handle(prompt("Sorry, I don't consent to an AI on this call", last=False))
    await session.handle(prompt("Sorry, I don't consent to an AI on this call", last=True))
    await anyio.sleep(0.05)
    assert recorder.texts() == [scripts.OBJECTION]
    assert recorder.ends() == 1
    assert recorder.sent[-1]["handoffData"] == '{"reason": "objection"}'
    session.close()


async def test_objection_during_announcement_leaves() -> None:
    session = SpikeSession(
        session_id="s1",
        call_sid="CA1",
        wake_phrases=(WAKE,),
        greeting="",
        max_session_seconds=3600,
        speech_seconds=lambda text: 5.0 if text == scripts.ANNOUNCEMENT else 0.0,
    )
    recorder = Recorder()
    session.attach(recorder)
    await session.handle(prompt(f"{WAKE} introduce yourself"))
    await session.handle(prompt("please leave, we can't have a third party"))
    await anyio.sleep(0.05)
    assert recorder.texts() == [scripts.ANNOUNCEMENT, scripts.OBJECTION]
    assert recorder.ends() == 1
    session.close()


async def test_leave_command_and_dtmf_nine() -> None:
    for message in (prompt(f"{WAKE} leave"), {"type": "dtmf", "digit": "9"}):
        session, recorder = make()
        await session.handle(message)
        await anyio.sleep(0.05)
        assert recorder.texts() == [scripts.OBJECTION]
        assert recorder.ends() == 1
        session.close()


async def test_nothing_spoken_after_leaving() -> None:
    session, recorder = make()
    await session.handle({"type": "dtmf", "digit": "9"})
    await anyio.sleep(0.05)
    recorder.sent.clear()
    await session.handle(prompt(f"{WAKE} introduce yourself"))
    await session.handle({"type": "dtmf", "digit": "1"})
    assert recorder.sent == []
    session.close()


async def test_echo_of_greeting_does_not_start() -> None:
    greeting = scripts.spike_greeting(WAKE)
    session = SpikeSession(
        session_id="s1",
        call_sid="CA1",
        wake_phrases=(WAKE,),
        greeting=greeting,
        max_session_seconds=3600,
    )
    recorder = Recorder()
    session.attach(recorder)
    await session.handle(prompt(f"merge me in then say {WAKE} introduce yourself"))
    assert recorder.sent == []
    session.close()


async def test_start_command_after_greeting_has_played() -> None:
    greeting = scripts.spike_greeting(WAKE)
    session = SpikeSession(
        session_id="s1",
        call_sid="CA1",
        wake_phrases=(WAKE,),
        greeting=greeting,
        max_session_seconds=3600,
        speech_seconds=lambda _: 0.0,
    )
    session._speaking_until = time.monotonic() - 10  # the greeting finished long ago
    recorder = Recorder()
    session.attach(recorder)
    await session.handle(prompt(f"{WAKE} introduce yourself"))
    assert recorder.texts() == [scripts.ANNOUNCEMENT]
    session.close()


async def test_session_limit_says_one_line_and_ends() -> None:
    session = SpikeSession(
        session_id="s1",
        call_sid="CA1",
        wake_phrases=(WAKE,),
        greeting="",
        max_session_seconds=0.02,
        speech_seconds=lambda _: 0.0,
    )
    recorder = Recorder()
    session.attach(recorder)
    await anyio.sleep(0.1)
    assert recorder.texts() == [scripts.SESSION_LIMIT]
    assert recorder.ends() == 1
    session.close()


async def test_other_messages_are_logged_not_spoken() -> None:
    session, recorder = make()
    await start(session, recorder)
    for message in (
        {"type": "info", "name": "agentSpeaking", "value": "on"},
        {"type": "interrupt", "utteranceUntilInterrupt": "I heard", "durationUntilInterruptMs": 9},
        {"type": "error", "description": "something"},
        {"type": "surprise"},
        {"type": "dtmf", "digit": "5"},
    ):
        await session.handle(message)
    assert recorder.sent == []
    session.close()


def test_speech_estimate() -> None:
    assert spike_session.estimate_speech_seconds("one two three four five") == pytest.approx(3.0)
