"""Test doubles: a scripted extractor, a fake call placer and a controllable clock."""

import asyncio
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.domain.promise import Action, Certainty, Kind, Party, Promise, PromiseDraft
from app.integrations.llm.base import ExtractionError, ExtractionResult

# ---- the wedding-ride story (AGENTS.md 1) --------------------------------------------------

REP_LINE = (
    "We'll email you by noon tomorrow showing that a van with a ramp has been assigned. "
    "To keep the ride, reply yes by four tomorrow afternoon. Your reference is four seven two nine."
)
CORRECTION_LINE = "Sorry, the last two digits are nine two. It's four seven nine two."


def draft(**overrides: object) -> PromiseDraft:
    values: dict[str, object] = {
        "existing_id": None,
        "replaces_id": None,
        "company": None,
        "party": Party.COMPANY,
        "kind": Kind.COMMITMENT,
        "action": Action.DOCUMENT,
        "what": "an email showing a van with a ramp is assigned",
        "success_test": "Does the email say a van with a ramp was assigned?",
        "expected_detail": "the van with a ramp",
        "amount_minor": None,
        "currency": None,
        "due_text": "by noon tomorrow",
        "reference": "4729",
        "rep_first_name": None,
        "conditions": None,
        "evidence": (
            "We'll email you by noon tomorrow showing that a van with a ramp has been assigned"
        ),
        "certainty": Certainty.FIRM,
    }
    values.update(overrides)
    return PromiseDraft(**values)  # type: ignore[arg-type]


def requirement_draft(**overrides: object) -> PromiseDraft:
    values: dict[str, object] = {
        "party": Party.USER,
        "kind": Kind.REQUIREMENT,
        "action": Action.OTHER,
        "what": "reply yes",
        "success_test": None,
        "expected_detail": None,
        "due_text": "by four tomorrow afternoon",
        "conditions": "to keep the ride",
        "evidence": "To keep the ride, reply yes by four tomorrow afternoon",
    }
    values.update(overrides)
    return draft(**values)


def story_response(transcript: str, current: Sequence[Promise]) -> ExtractionResult:
    """What a good extractor returns for the story, including the corrected reference."""
    if "van with a ramp" not in transcript:
        return ExtractionResult((), objection=False)
    reference = "4792" if "four seven nine two" in transcript else "4729"
    by_kind = {p.kind: p.id for p in current}
    return ExtractionResult(
        (
            draft(reference=reference, existing_id=by_kind.get(Kind.COMMITMENT)),
            requirement_draft(reference=reference, existing_id=by_kind.get(Kind.REQUIREMENT)),
        ),
        objection=False,
    )


Responder = Callable[[str, Sequence[Promise]], ExtractionResult]


@dataclass
class ScriptedExtractor:
    """Stands in for the LLM. Records every transcript it was sent."""

    respond: Responder = story_response
    delay: float = 0.0
    fail: bool = False
    seen: list[str] = field(default_factory=list)

    async def extract(self, transcript: str, current: Sequence[Promise]) -> ExtractionResult:
        self.seen.append(transcript)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise ExtractionError("scripted_failure")
        return self.respond(transcript, current)

    async def aclose(self) -> None:
        return None


@dataclass
class FakeCalls:
    """Records dials instead of calling Twilio."""

    placed: list[tuple[str, str]] = field(default_factory=list)
    existing_call: str | None = None
    lookups: int = 0
    fail_with: Exception | None = None

    async def place_followup(self, *, to: str, job_id: str) -> str:
        if self.fail_with is not None:
            raise self.fail_with
        self.placed.append((to, job_id))
        return f"CA{len(self.placed):032d}"

    async def find_call(self, *, to: str, since: datetime) -> str | None:
        self.lookups += 1
        return self.existing_call


class Clock:
    """Wall-clock time the test controls."""

    def __init__(self, start: datetime) -> None:
        self.now = start.astimezone(UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


def words_in(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


# ---- test calls: Twilio conferences, Gemini voices and code calls ---------------------------


@dataclass
class FakeConferences:
    """Records conference legs instead of dialling them."""

    added: list[dict[str, object]] = field(default_factory=list)
    ended: list[str] = field(default_factory=list)

    async def add(
        self,
        conference: str,
        *,
        from_: str,
        to: str,
        label: str,
        time_limit: int,
        end_conference_on_exit: bool = False,
    ) -> str:
        self.added.append(
            {
                "conference": conference,
                "from": from_,
                "to": to,
                "label": label,
                "ends": end_conference_on_exit,
            }
        )
        return f"CA{len(self.added):032d}"

    async def end(self, conference: str) -> None:
        self.ended.append(conference)


class FakeVoiceAgent:
    """A Gemini voice that replays scripted events and records what it was sent."""

    def __init__(
        self,
        events: list[object] | None = None,
        on_text: "Callable[[FakeVoiceAgent, str], None] | None" = None,
    ) -> None:
        self.audio: list[tuple[bytes, int]] = []
        self.texts: list[str] = []
        self._on_text = on_text
        self._events: asyncio.Queue[object | None] = asyncio.Queue()
        for event in events or []:
            self._events.put_nowait(event)

    def emit(self, event: object | None) -> None:
        """Queue an event; None ends the session."""
        self._events.put_nowait(event)

    async def send_audio(self, pcm16: bytes, rate: int) -> None:
        self.audio.append((pcm16, rate))

    async def send_text(self, text: str) -> None:
        self.texts.append(text)
        if self._on_text is not None:
            self._on_text(self, text)

    async def events(self):  # noqa: ANN201 - an async iterator of voice events
        while True:
            event = await self._events.get()
            if event is None:
                return
            yield event


def read_aloud(agent: "FakeVoiceAgent", text: str) -> None:
    """A witness voice that reads each line exactly: audio, its transcript, then turn complete."""
    from app.domain.persona import WITNESS_SAY_PREFIX
    from app.integrations.gemini.live import AudioOut, SpokeText, TurnComplete

    line = text.removeprefix(WITNESS_SAY_PREFIX).strip()
    agent.emit(AudioOut(b"\x00\x00" * 2400))  # 100 ms of silence at 24 kHz
    agent.emit(SpokeText(line, True))
    agent.emit(TurnComplete())


@dataclass
class FakeVoices:
    """Hands out FakeVoiceAgents and remembers the persona each was given.

    Witness voices read their lines aloud at once; other agents replay `script`.
    """

    agents: list[FakeVoiceAgent] = field(default_factory=list)
    personas: list[object] = field(default_factory=list)
    script: list[object] = field(default_factory=list)

    def agent_for(self, role: str) -> "FakeVoiceAgent":
        for agent, persona in zip(self.agents, self.personas, strict=True):
            if getattr(persona, "role", None) == role:
                return agent
        raise AssertionError(f"no {role} agent")

    def connect(self, persona: object):  # noqa: ANN201 - an async context manager
        voices = self
        reads = getattr(persona, "role", None) == "witness_voice"

        class _Session:
            async def __aenter__(self) -> FakeVoiceAgent:
                agent = FakeVoiceAgent(
                    None if reads else list(voices.script), read_aloud if reads else None
                )
                voices.agents.append(agent)
                voices.personas.append(persona)
                return agent

            async def __aexit__(self, *_: object) -> None:
                return None

        return _Session()


@dataclass
class FakeCodeCaller:
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def place_code_call(self, *, to: str, code: str) -> str:
        self.calls.append((to, code))
        return "CA_CODE"
