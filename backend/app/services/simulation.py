"""Test calls from the website: a Twilio conference with simulated people and the real witness.

Three of our numbers take part:
- the company number answers with a Gemini voice playing a fictional representative;
- the customer number answers with a Gemini voice playing the caller (when nobody speaks from
  the browser), and later answers the witness's follow-up call;
- the witness number is the real witness on Conversation Relay, exactly as on a phone call.

Each line is a conference participant dialled from one of our numbers. The inbound call that
results is matched back to the test call by role and caller ID, so only one test call runs at a
time: that keeps the matching unambiguous and the cost predictable.
"""

import asyncio
import contextlib
import hashlib
import secrets
import uuid
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from difflib import SequenceMatcher
from enum import StrEnum
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.database import Database
from app.db.models import TestCall
from app.domain.conversation import Heard, KeyPressed
from app.domain.persona import Persona
from app.domain.promise import Certainty, Kind, Party, Promise
from app.domain.scheduling import zone_of
from app.integrations.gemini.live import VoiceAgent
from app.integrations.twilio.calls import CallError
from app.observability.log import log_event
from app.services.clock import Monotonic, WallClock, monotonic, utc_now
from app.services.events import ADMIN_TOPIC, EventBus, test_call_topic
from app.services.live_session import LiveSession, SessionObserver
from app.simulation.personas import (
    company_persona,
    customer_persona,
    default_company_persona,
    followup_persona,
)
from app.simulation.scenarios import SCENARIOS, Outcome, Twist, day_word

LEG_WAIT_SECONDS = 60.0  # how long a dialled leg may take to reach our webhook
TICKET_SECONDS = 120.0
ZONE_WORDS = {
    "America/New_York": "Eastern",
    "America/Chicago": "Central",
    "America/Denver": "Mountain",
    "America/Phoenix": "Arizona",
    "America/Los_Angeles": "Pacific",
    "America/Anchorage": "Alaska",
    "Pacific/Honolulu": "Hawaii",
}


class Mode(StrEnum):
    YOU = "you"  # the account holder speaks from the browser
    AI = "ai"  # a Gemini voice plays the caller; the account holder watches


class Leg(StrEnum):
    BROWSER = "browser"
    COMPANY = "company"
    CUSTOMER = "customer"
    WITNESS = "witness"


class TestCallStatus(StrEnum):
    __test__ = False  # not a pytest test class

    STARTING = "starting"
    LIVE = "live"
    ENDED = "ended"


class TestCallError(Exception):
    """A reason code the website shows in words: busy, daily_limit, not_configured, ..."""

    __test__ = False  # not a pytest test class

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Conferences(Protocol):
    async def add(
        self,
        conference: str,
        *,
        from_: str,
        to: str,
        label: str,
        time_limit: int,
        end_conference_on_exit: bool = False,
    ) -> str: ...

    async def end(self, conference: str) -> None: ...


class LiveSessions(Protocol):
    def live(self, session_id: str) -> LiveSession | None: ...


@dataclass(frozen=True, slots=True)
class Numbers:
    witness: str
    company: str
    customer: str


@dataclass(frozen=True, slots=True)
class SimSettings:
    wake_phrase: str
    company_voice: str
    customer_voice: str
    allowed_callers: frozenset[str]
    max_call_seconds: int
    daily_limit: int
    account_daily_limit: int


@dataclass(frozen=True, slots=True)
class StreamTicket:
    """Everything a simulated voice needs once Twilio opens its media stream."""

    persona: Persona
    test_call_id: str | None
    # Which party each transcript belongs to on the call screen; None means not shown.
    spoke_as: str | None
    heard_as: str | None


@dataclass(frozen=True, slots=True)
class WitnessLink:
    test_call_id: str
    identity: str
    zone_name: str | None


@dataclass
class _Active:
    id: str
    account_id: str | None
    mode: Mode
    scenario_id: str
    twist: Twist
    conference: str
    identity: str  # who the witness serves: the browser, or the simulated customer's number
    owner_identity: str  # the account holder's browser, which may listen in
    zone_name: str | None
    previous_reference: str | None
    started: float
    pending: dict[Leg, float] = field(default_factory=dict)
    witness_added: bool = False
    witness_session_id: str | None = None
    agents: dict[Leg, VoiceAgent] = field(default_factory=dict)
    witness_lines: deque[str] = field(default_factory=lambda: deque(maxlen=6))
    last_reference: str | None = None
    shown_previous_reference: str | None = None
    tasks: set[asyncio.Task[None]] = field(default_factory=set)


WITNESS_STATES = {
    "GREETING": "waiting",
    "CONSENT": "waiting",
    "WAITING_FOR_MERGE": "waiting",
    "ANNOUNCING": "waiting",
    "LISTENING": "listening",
    "RECAPPING": "listening",
    "AWAITING_REPLY": "listening",
    "PRACTICE": "listening",
    "LEAVING": "left",
    "ENDED": "left",
}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _capitalise(text: str) -> str:
    return text[:1].upper() + text[1:]


def notes_payload(
    promises: Sequence[Promise], previous_reference: str | None
) -> dict[str, Any] | None:
    """The witness's notes in the shape the call screen draws (frontend `Notes`)."""
    open_promises = [p for p in promises if p.is_open]
    commitment = next(
        (p for p in open_promises if p.kind is Kind.COMMITMENT and p.party is Party.COMPANY),
        open_promises[0] if open_promises else None,
    )
    if commitment is None:
        return None
    requirement = next((p for p in open_promises if p.kind is Kind.REQUIREMENT), None)
    need = "Nothing"
    if requirement is not None:
        need = _capitalise(requirement.what)
        if requirement.conditions:
            need += f", {requirement.conditions}"
    due = None
    if commitment.due_at is not None:
        due = {
            "at": commitment.due_at.astimezone(UTC).isoformat(),
            "hasTime": commitment.due_has_time,
        }
    return {
        "what": _capitalise(commitment.what),
        "due": due,
        "need": need,
        "reference": commitment.reference or "",
        "previousReference": previous_reference,
        "hedged": commitment.certainty is Certainty.HEDGED,
    }


class _WitnessObserver(SessionObserver):
    """Passes a test call's witness activity to that call's owner."""

    def __init__(self, service: "SimulationService", test_call_id: str) -> None:
        self._service = service
        self._id = test_call_id

    def spoke(self, text: str) -> None:
        self._service.witness_spoke(self._id, text)

    def state(self, state: str) -> None:
        self._service.publish(
            self._id, {"type": "witness", "state": WITNESS_STATES.get(state, "waiting")}
        )

    def notes(self, promises: Sequence[Promise]) -> None:
        self._service.witness_notes(self._id, promises)

    def read_back(self) -> None:
        self._service.publish(self._id, {"type": "readBack"})

    def ended(self, reason: str) -> None:
        self._service.publish(self._id, {"type": "witness", "state": "left"})


class SimulationService:
    def __init__(
        self,
        *,
        db: Database,
        bus: EventBus,
        conferences: Conferences | None,
        numbers: Numbers | None,
        settings: SimSettings,
        clock: WallClock = utc_now,
        ticks: Monotonic = monotonic,
    ) -> None:
        self._db = db
        self._bus = bus
        self._conferences = conferences
        self._numbers = numbers
        self._settings = settings
        self._clock = clock
        self._ticks = ticks
        self._active: _Active | None = None
        self._tickets: dict[str, tuple[StreamTicket, float]] = {}
        self._sessions: LiveSessions | None = None
        self._lock = asyncio.Lock()

    @property
    def ready(self) -> bool:
        return self._conferences is not None and self._numbers is not None

    @property
    def has_active(self) -> bool:
        return self._active is not None

    def _publish_admin(self, active: _Active, status: str) -> None:
        self._bus.publish(
            ADMIN_TOPIC,
            {
                "type": "testCall",
                "id": active.id,
                "status": status,
                "mode": active.mode.value,
                "scenario": active.scenario_id,
                "at": self._clock().isoformat(),
            },
        )

    def attach_sessions(self, sessions: LiveSessions) -> None:
        self._sessions = sessions

    def publish(self, test_call_id: str, event: dict[str, Any]) -> None:
        self._bus.publish(test_call_topic(test_call_id), event)

    def active_for(self, test_call_id: str, account_id: str | None) -> _Active:
        active = self._active
        if active is None or active.id != test_call_id or active.account_id != account_id:
            raise TestCallError("not_found")
        return active

    # ---- starting ------------------------------------------------------------------------------

    async def start(
        self,
        *,
        account_id: str,
        identity: str,
        zone_name: str | None,
        mode: Mode,
        scenario_id: str,
        twist: Twist,
        previous_reference: str | None,
        test_call_id: str | None = None,
    ) -> str:
        if not self.ready:
            raise TestCallError("not_configured")
        if scenario_id not in SCENARIOS:
            raise TestCallError("unknown_scenario")
        async with self._lock:
            await self._expire_stale()
            if self._active is not None:
                raise TestCallError("busy")
            await self._check_limits(account_id)
            test_call_id = test_call_id or str(uuid.uuid4())
            conference = f"test-{test_call_id}"
            try:
                async with self._db.session() as session:
                    session.add(
                        TestCall(
                            id=test_call_id,
                            account_id=account_id,
                            mode=mode.value,
                            scenario=scenario_id,
                            twist=twist.value,
                            status=TestCallStatus.STARTING.value,
                            conference_name=conference,
                            created_at=self._clock(),
                        )
                    )
            except IntegrityError as error:
                raise TestCallError("duplicate_id") from error
            active = _Active(
                id=test_call_id,
                account_id=account_id,
                mode=mode,
                scenario_id=scenario_id,
                twist=twist,
                conference=conference,
                identity=identity if mode is Mode.YOU else self._require_numbers().customer,
                owner_identity=identity,
                zone_name=zone_name,
                previous_reference=previous_reference,
                started=self._ticks(),
            )
            self._active = active
        self._spawn(active, self._end_after_limit(active))
        self._publish_admin(active, TestCallStatus.STARTING.value)
        if mode is Mode.AI:
            self._spawn(active, self._dial_ai_call(active))
        log_event("test_call_started", kind=mode.value, job_id=test_call_id)
        return test_call_id

    async def _check_limits(self, account_id: str) -> None:
        since = self._clock().replace(hour=0, minute=0, second=0, microsecond=0)
        async with self._db.session() as session:
            today = await session.scalar(
                select(func.count()).select_from(TestCall).where(TestCall.created_at >= since)
            )
            mine = await session.scalar(
                select(func.count())
                .select_from(TestCall)
                .where(TestCall.created_at >= since, TestCall.account_id == account_id)
            )
        if (today or 0) >= self._settings.daily_limit:
            raise TestCallError("daily_limit")
        if (mine or 0) >= self._settings.account_daily_limit:
            raise TestCallError("account_limit")

    async def calls_left(self, account_id: str) -> int:
        since = self._clock().replace(hour=0, minute=0, second=0, microsecond=0)
        async with self._db.session() as session:
            mine = await session.scalar(
                select(func.count())
                .select_from(TestCall)
                .where(TestCall.created_at >= since, TestCall.account_id == account_id)
            )
        return max(0, self._settings.account_daily_limit - int(mine or 0))

    def _require_numbers(self) -> Numbers:
        if self._numbers is None:
            raise TestCallError("not_configured")
        return self._numbers

    async def _dial(self, active: _Active, leg: Leg, *, from_: str, to: str, ends: bool) -> None:
        if self._conferences is None:
            return
        active.pending[leg] = self._ticks() + LEG_WAIT_SECONDS
        try:
            await self._conferences.add(
                active.conference,
                from_=from_,
                to=to,
                label=leg.value,
                time_limit=self._settings.max_call_seconds,
                end_conference_on_exit=ends,
            )
        except CallError as error:
            active.pending.pop(leg, None)
            log_event("test_call_leg_failed", job_id=active.id, error=str(error), kind=leg.value)
            self.publish(active.id, {"type": "problem", "code": "dial_failed", "leg": leg.value})
            return
        self.publish(active.id, {"type": "leg", "leg": leg.value, "status": "dialling"})

    async def _dial_ai_call(self, active: _Active) -> None:
        numbers = self._require_numbers()
        await self._mark_live(active)
        # The customer leg ends the conference when the simulated caller hangs up.
        await self._dial(
            active, Leg.CUSTOMER, from_=numbers.company, to=numbers.customer, ends=True
        )
        await self._dial(
            active, Leg.COMPANY, from_=numbers.customer, to=numbers.company, ends=False
        )

    async def browser_joined(self, test_call_id: str, identity: str) -> str | None:
        """The TwiML App webhook: the browser is joining. Returns the conference, or None."""
        active = self._active
        if (
            active is None
            or active.id != test_call_id
            or active.mode is not Mode.YOU
            or active.identity != identity
        ):
            return None
        numbers = self._require_numbers()
        await self._mark_live(active)
        self._spawn(
            active,
            self._dial(active, Leg.COMPANY, from_=numbers.customer, to=numbers.company, ends=False),
        )
        self.publish(active.id, {"type": "leg", "leg": Leg.BROWSER.value, "status": "joined"})
        return active.conference

    def listener_conference(self, test_call_id: str, identity: str) -> str | None:
        """The account holder may listen in, muted, to a call a simulated caller is making."""
        active = self._active
        if (
            active is None
            or active.id != test_call_id
            or active.mode is not Mode.AI
            or active.owner_identity != identity
        ):
            return None
        return active.conference

    async def _mark_live(self, active: _Active) -> None:
        async with self._db.session() as session:
            row = await session.get(TestCall, active.id)
            if row is not None and row.status == TestCallStatus.STARTING.value:
                row.status = TestCallStatus.LIVE.value

    # ---- matching inbound legs -----------------------------------------------------------------

    def _claim(self, leg: Leg, from_: str, expected_from: str) -> _Active | None:
        active = self._active
        if active is None or from_ != expected_from:
            return None
        deadline = active.pending.get(leg)
        if deadline is None or deadline < self._ticks():
            return None
        del active.pending[leg]
        return active

    async def answer(self, *, to: str, from_: str) -> StreamTicket | None:
        """A call reached the company or customer number. Returns what should answer it."""
        numbers = self._numbers
        if numbers is None:
            return None
        ours = {numbers.witness, numbers.company, numbers.customer}
        if from_ not in ours and from_ not in self._settings.allowed_callers:
            log_event("sim_caller_refused", reason="not_allowed")
            return None
        settings = self._settings
        if to == numbers.company:
            active = self._claim(Leg.COMPANY, from_, numbers.customer)
            if active is not None:
                scenario = SCENARIOS[active.scenario_id]
                persona = company_persona(
                    scenario,
                    active.twist,
                    day=self._day(active.zone_name, scenario.working_days),
                    voice=settings.company_voice,
                    previous_reference=active.previous_reference,
                )
                heard_as = "you" if active.mode is Mode.YOU else None
                return StreamTicket(persona, active.id, spoke_as="company", heard_as=heard_as)
            # A tester rang the company number directly: play the wedding-ride story.
            return StreamTicket(
                default_company_persona(day=self._day(None, 1), voice=settings.company_voice),
                None,
                None,
                None,
            )
        if to == numbers.customer:
            active = self._claim(Leg.CUSTOMER, from_, numbers.company)
            if active is not None:
                zone_word = ZONE_WORDS.get(active.zone_name or "", "Eastern")
                persona = customer_persona(
                    SCENARIOS[active.scenario_id],
                    wake_phrase=settings.wake_phrase,
                    time_zone_name=zone_word,
                    voice=settings.customer_voice,
                )
                return StreamTicket(persona, active.id, spoke_as="you", heard_as=None)
            if from_ == numbers.witness:
                return await self.followup_ticket()
        return None

    async def followup_ticket(self) -> StreamTicket | None:
        """The witness is ringing the simulated customer back about its latest test call."""
        async with self._db.session() as session:
            row = await session.scalar(
                select(TestCall)
                .where(TestCall.mode == Mode.AI.value)
                .order_by(TestCall.created_at.desc())
                .limit(1)
            )
        if row is None or row.scenario not in SCENARIOS:
            return None
        persona = followup_persona(
            SCENARIOS[row.scenario], Outcome.PARTIAL, voice=self._settings.customer_voice
        )
        return StreamTicket(persona, row.id, spoke_as="you", heard_as=None)

    def issue_ticket(self, ticket: StreamTicket) -> str:
        now = self._ticks()
        for key in [k for k, (_, expiry) in self._tickets.items() if expiry < now]:
            del self._tickets[key]
        token = secrets.token_urlsafe(32)
        self._tickets[_hash(token)] = (ticket, now + TICKET_SECONDS)
        return token

    def claim_ticket(self, token: str) -> StreamTicket | None:
        """Single use: the media stream's <Parameter> token, checked when the stream starts."""
        entry = self._tickets.pop(_hash(token), None)
        if entry is None or entry[1] < self._ticks():
            return None
        return entry[0]

    def claim_witness_leg(self, from_: str) -> WitnessLink | None:
        """The witness number is answering a test call's conference leg."""
        numbers = self._numbers
        if numbers is None:
            return None
        active = self._claim(Leg.WITNESS, from_, numbers.customer)
        if active is None:
            return None
        return WitnessLink(active.id, active.identity, active.zone_name)

    def witness_observer(self, test_call_id: str) -> SessionObserver:
        return _WitnessObserver(self, test_call_id)

    def witness_session_started(self, test_call_id: str, session_id: str) -> None:
        active = self._active
        if active is not None and active.id == test_call_id:
            active.witness_session_id = session_id
            self.publish(test_call_id, {"type": "witness", "state": "waiting"})

    # ---- what was said -------------------------------------------------------------------------

    def agent_connected(self, test_call_id: str | None, leg: Leg, agent: VoiceAgent) -> None:
        active = self._active
        if active is not None and active.id == test_call_id:
            active.agents[leg] = agent
            self.publish(active.id, {"type": "leg", "leg": leg.value, "status": "joined"})

    def agent_disconnected(self, test_call_id: str | None, leg: Leg) -> None:
        active = self._active
        if active is None or active.id != test_call_id:
            return
        active.agents.pop(leg, None)
        self.publish(active.id, {"type": "leg", "leg": leg.value, "status": "left"})
        if leg is Leg.CUSTOMER and active.mode is Mode.AI:
            self._spawn(active, self.end(active.id, "caller_left"))

    def caption(self, test_call_id: str | None, who: str, text: str) -> None:
        """A transcript line from a simulated voice. Never stored or logged."""
        text = text.strip()
        active = self._active
        if not text or test_call_id is None:
            return
        heard_by_company = (
            who == "you"
            and active is not None
            and active.id == test_call_id
            and active.mode is Mode.YOU
        )
        if heard_by_company and active is not None and self._is_witness_echo(active, text):
            return
        self.publish(test_call_id, {"type": "caption", "who": who, "text": text})

    def _is_witness_echo(self, active: _Active, text: str) -> bool:
        """What the company voice heard includes the witness: keep only the person's words."""
        lowered = text.lower()
        return any(
            SequenceMatcher(None, lowered, line.lower()).ratio() > 0.6 or lowered in line.lower()
            for line in active.witness_lines
        )

    def witness_spoke(self, test_call_id: str, text: str) -> None:
        active = self._active
        if active is not None and active.id == test_call_id:
            active.witness_lines.append(text)
        self.publish(test_call_id, {"type": "caption", "who": "witness", "text": text})

    def witness_notes(self, test_call_id: str, promises: Sequence[Promise]) -> None:
        active = self._active
        previous = None
        if active is not None and active.id == test_call_id:
            payload = notes_payload(promises, None)
            reference = payload["reference"] if payload else None
            if active.last_reference and reference and reference != active.last_reference:
                active.shown_previous_reference = active.last_reference
            if reference:
                active.last_reference = reference
            previous = active.shown_previous_reference
        self.publish(test_call_id, {"type": "notes", "notes": notes_payload(promises, previous)})

    # ---- commands from the call screen ---------------------------------------------------------

    async def command(self, test_call_id: str, account_id: str, command: str) -> None:
        active = self.active_for(test_call_id, account_id)
        if command == "add":
            if not active.witness_added:
                active.witness_added = True
                numbers = self._require_numbers()
                self.publish(
                    active.id,
                    {"type": "caption", "who": None, "text": "Adding the witness to the call."},
                )
                await self._dial(
                    active, Leg.WITNESS, from_=numbers.customer, to=numbers.witness, ends=False
                )
            return
        session = self._witness(active)
        if session is None:
            raise TestCallError("witness_absent")
        wake = self._settings.wake_phrase
        events: dict[str, object] = {
            "introduce": KeyPressed("1"),
            "leave": KeyPressed("9"),
            "recap": Heard(f"{wake}, what did you get?", final=True, at=self._clock()),
            "object": Heard("I don't consent to an AI on this call.", final=True, at=self._clock()),
        }
        event = events.get(command)
        if event is None:
            raise TestCallError("unknown_command")
        await session.dispatch(event)

    async def say(self, test_call_id: str, account_id: str, text: str, to: str) -> None:
        """A typed remark: shown as yours, and given to the company voice or the witness."""
        active = self.active_for(test_call_id, account_id)
        words = text.strip()[:300]
        if not words:
            return
        self.publish(active.id, {"type": "caption", "who": "you", "text": words})
        if to == "witness":
            session = self._witness(active)
            if session is None:
                raise TestCallError("witness_absent")
            await session.dispatch(
                Heard(f"{self._settings.wake_phrase}, {words}", final=True, at=self._clock())
            )
            return
        agent = active.agents.get(Leg.COMPANY)
        if agent is not None:
            await agent.send_text(f'The customer says: "{words}"')

    def _witness(self, active: _Active) -> LiveSession | None:
        if active.witness_session_id is None or self._sessions is None:
            return None
        return self._sessions.live(active.witness_session_id)

    # ---- ending --------------------------------------------------------------------------------

    async def end(self, test_call_id: str, reason: str, account_id: str | None = None) -> None:
        async with self._lock:
            active = self._active
            if active is None or active.id != test_call_id:
                return
            if account_id is not None and active.account_id != account_id:
                raise TestCallError("not_found")
            self._active = None
        if self._conferences is not None:
            try:
                await self._conferences.end(active.conference)
            except CallError as error:
                log_event("test_call_end_failed", job_id=active.id, error=str(error))
        async with self._db.session() as session:
            row = await session.get(TestCall, active.id)
            if row is not None and row.status != TestCallStatus.ENDED.value:
                row.status = TestCallStatus.ENDED.value
                row.end_reason = reason[:32]
                row.ended_at = self._clock()
        self.publish(active.id, {"type": "ended", "reason": reason})
        self._publish_admin(active, TestCallStatus.ENDED.value)
        current = asyncio.current_task()
        for task in list(active.tasks):
            if task is not current:
                task.cancel()
        log_event("test_call_ended", job_id=active.id, reason=reason)

    async def _end_after_limit(self, active: _Active) -> None:
        warning = max(0, self._settings.max_call_seconds - 120)
        await asyncio.sleep(warning)
        self.publish(active.id, {"type": "nearlyOver"})
        await asyncio.sleep(self._settings.max_call_seconds - warning)
        await self.end(active.id, "time_limit")

    async def _expire_stale(self) -> None:
        active = self._active
        if (
            active is not None
            and self._ticks() - active.started > self._settings.max_call_seconds + 60
        ):
            self._active = None

    def followup_scheduled(
        self, test_call_id: str, at: datetime | None, refusal: str | None
    ) -> None:
        self.publish(
            test_call_id,
            {
                "type": "followUp",
                "at": at.astimezone(UTC).isoformat() if at else None,
                "refusal": refusal,
            },
        )

    def _spawn(self, active: _Active, work: Any) -> None:
        task = asyncio.create_task(self._guard(work))
        active.tasks.add(task)
        task.add_done_callback(active.tasks.discard)

    async def _guard(self, work: Any) -> None:
        try:
            await work
        except asyncio.CancelledError:
            raise
        except Exception as error:
            log_event("test_call_task_failed", error=type(error).__name__)

    def _day(self, zone_name: str | None, working_days: int) -> str:
        zone = zone_of(zone_name) or UTC
        return day_word(self._clock().astimezone(zone).date(), working_days)

    async def close(self) -> None:
        active = self._active
        if active is not None:
            with contextlib.suppress(Exception):
                await self.end(active.id, "shutdown")
