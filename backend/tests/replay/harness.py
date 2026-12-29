"""A fake Conversation Relay client that plays message sequences into the real session stack."""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.db.database import Database
from app.domain.conversation import Voice
from app.integrations.twilio.relay_messages import Setup
from app.services.channels import RelayChannel
from app.services.consent import ConsentService
from app.services.followups import CallPolicy, FollowupService
from app.services.live_session import LiveSession, Voices
from app.services.sessions import Accepted, SessionManager, SessionSettings
from tests.conftest import CALLER, WAKE
from tests.fakes import Clock, ScriptedExtractor

SETTLE = 0.05  # long enough for zero-length speech, timers and extraction to run


class Ticks:
    """Monotonic time the test controls, for echo detection and the transcript window."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@dataclass
class Stack:
    db: Database
    clock: Clock
    ticks: Ticks
    extractor: ScriptedExtractor
    followups: FollowupService
    sessions: SessionManager


def build_stack(
    db: Database, *, start: datetime, extractor: ScriptedExtractor | None = None
) -> Stack:
    clock = Clock(start)
    ticks = Ticks()
    db._clock = clock  # stamps rows with the test's time
    followups = FollowupService(
        db,
        CallPolicy(
            callbacks_enabled=True,
            allowed_countries=frozenset({"US", "CA"}),
            max_daily_calls=100,
            practice_delay=timedelta(seconds=60),
        ),
        clock=clock,
    )
    scripted = extractor or ScriptedExtractor()
    sessions = SessionManager(
        db=db,
        settings=SessionSettings(
            wake_phrases=(WAKE,),
            voices=Voices(witness=None, practice_rep="rep-voice"),
            max_session_seconds=1200,
            reverse_merge=True,
        ),
        extractor=scripted,
        consent=ConsentService(db),
        followups=followups,
        clock=clock,
        ticks=ticks,
        speech_seconds=lambda _: 0.0,
    )
    return Stack(db, clock, ticks, scripted, followups, sessions)


@dataclass
class Call:
    """One live relay connection."""

    session: LiveSession
    ticks: Ticks
    sent: list[dict[str, Any]] = field(default_factory=list)

    async def _send(self, message: dict[str, Any]) -> None:
        self.sent.append(message)

    async def say(self, text: str, *, partial: bool = False) -> None:
        self.ticks.advance(5)  # turns are seconds apart, so our last line is not echo
        if partial:
            await self.session.handle_raw(
                json.dumps({"type": "prompt", "voicePrompt": text, "last": False})
            )
        await self.session.handle_raw(
            json.dumps({"type": "prompt", "voicePrompt": text, "last": True})
        )
        await self.quiet()

    async def press(self, digit: str) -> None:
        await self.session.handle_raw(json.dumps({"type": "dtmf", "digit": digit}))
        await self.quiet()

    async def quiet(self, *, still: float = 0.06, longest: float = 3.0) -> None:
        """Wait until the session has no work in flight and has sent nothing for `still` s."""
        waited = 0.0
        seen = len(self.sent)
        quiet_for = 0.0
        while quiet_for < still and waited < longest:
            await asyncio.sleep(0.02)
            waited += 0.02
            if len(self.sent) == seen and not self.session.has_pending_work:
                quiet_for += 0.02
            else:
                seen, quiet_for = len(self.sent), 0.0

    def spoken(self) -> list[str]:
        return [m["token"] for m in self.sent if m["type"] == "text"]

    def take(self) -> list[str]:
        """Lines spoken since the last call."""
        lines = self.spoken()
        self.sent = [m for m in self.sent if m["type"] != "text"]
        return lines

    def ended(self) -> list[str]:
        return [json.loads(m["handoffData"])["reason"] for m in self.sent if m["type"] == "end"]


async def settle(seconds: float = SETTLE) -> None:
    await asyncio.sleep(seconds)


async def connect(stack: Stack, plan: Accepted, call_sid: str, relay_id: str = "VX1") -> Call:
    setup = Setup(
        session_id=relay_id,
        call_sid=call_sid,
        caller=CALLER,
        direction="inbound",
        custom_parameters={"session_id": plan.session_id, "token": plan.token},
    )
    opened = await stack.sessions.open(setup)
    assert opened is not None
    session, is_new = opened
    call = Call(session, stack.ticks)
    session.attach(RelayChannel(call._send, {Voice.PRACTICE_REP: "rep-voice"}))
    if is_new:
        await session.start()
    stack.ticks.advance(10)  # the greeting has finished playing
    return call


async def dial_in(stack: Stack, call_sid: str = "CA1") -> Call:
    plan = await stack.sessions.begin_inbound(call_sid=call_sid, caller=CALLER)
    assert isinstance(plan, Accepted), plan
    return await connect(stack, plan, call_sid)
