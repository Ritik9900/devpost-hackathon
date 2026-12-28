"""Session lifecycle: issue at webhook time, open on the WebSocket, finalize once (AGENTS.md 7.4).

- Webhooks create the `call_sessions` row and a random single-use token, passed as a <Parameter>.
- The WebSocket `setup` message must carry that token. It is accepted once for a new connection,
  and again only for a reconnect of the same relay session.
- Live sessions are held in memory, which is why the app runs as one `api` instance. A detached
  session is kept for 60 seconds in case Twilio reconnects. After a process restart a reconnect is
  rebuilt from Postgres: the transcript is lost by design, the promises are not.
- Webhooks do no LLM or Memory work, and a database failure gives the caller a static apology.
"""

import asyncio
import contextlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, timedelta
from functools import partial

from sqlalchemy.exc import SQLAlchemyError

from app.db.crypto import token_hash, tokens_match
from app.db.database import Database
from app.db.repositories import Repositories, SessionRecord
from app.domain import scripts
from app.domain.conversation import HungUp, SessionKind
from app.domain.followup import FollowupConfig, FollowupMachine
from app.domain.limits import MAX_INBOUND_SESSIONS_PER_NUMBER_PER_DAY, ConsentKind
from app.domain.phones import is_callable, single_time_zone
from app.domain.promise import Kind
from app.domain.scheduling import ACTIVE_JOB_STATUSES, JobKind, zone_of
from app.domain.session import SessionConfig, SessionMachine
from app.domain.speech import spoken_day
from app.integrations.llm.base import Extractor
from app.integrations.twilio.relay_messages import Setup
from app.observability.log import log_event
from app.services.call_session import WitnessSession
from app.services.clock import Monotonic, WallClock, monotonic, utc_now
from app.services.consent import ConsentService
from app.services.extraction import (
    ExtractionPipeline,
    NotesCallback,
    ObjectionCallback,
    PromiseStore,
)
from app.services.followup_session import FollowupSession
from app.services.followups import FollowupService
from app.services.live_session import LiveSession, SessionContext, Voices

TOKEN_TTL = timedelta(minutes=5)
RESUME_WINDOW_SECONDS = 60.0
_DB_ERRORS = (SQLAlchemyError, OSError)


@dataclass(frozen=True, slots=True)
class SessionSettings:
    wake_phrases: tuple[str, ...]
    voices: Voices
    max_session_seconds: float
    reverse_merge: bool


@dataclass(frozen=True, slots=True)
class Accepted:
    session_id: str
    token: str
    greeting: str


@dataclass(frozen=True, slots=True)
class Refused:
    message: str | None  # spoken before hanging up, or None to hang up silently
    reason: str


@dataclass(frozen=True, slots=True)
class Voicemail:
    message: str


Plan = Accepted | Refused | Voicemail


@dataclass
class _Live:
    session: LiveSession
    relay_session_id: str
    expiry: asyncio.TimerHandle | None = None
    finalized: bool = field(default=False)


class SessionManager:
    def __init__(
        self,
        *,
        db: Database,
        settings: SessionSettings,
        extractor: Extractor | None,
        consent: ConsentService,
        followups: FollowupService,
        clock: WallClock = utc_now,
        ticks: Monotonic = monotonic,
        resume_window_seconds: float = RESUME_WINDOW_SECONDS,
        speech_seconds: Callable[[str], float] | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._extractor = extractor
        self._consent = consent
        self._followups = followups
        self._clock = clock
        self._ticks = ticks
        self._resume_window = resume_window_seconds
        self._speech_seconds = speech_seconds
        self._live: dict[str, _Live] = {}  # by our session id
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def _wake(self) -> str:
        return self._settings.wake_phrases[0]

    # ---- webhooks ----------------------------------------------------------------------------

    async def begin_inbound(self, *, call_sid: str, caller: str) -> Plan:
        if not is_callable(caller):
            return Refused(scripts.NO_CALLER_ID, "no_caller_id")
        try:
            async with self._db.unit() as repo:
                return await self._issue_inbound(repo, call_sid=call_sid, caller=caller)
        except _DB_ERRORS as error:
            log_event("inbound_unavailable", call_sid=call_sid, error=type(error).__name__)
            return Refused(scripts.UNAVAILABLE, "database")

    async def _issue_inbound(self, repo: Repositories, *, call_sid: str, caller: str) -> Plan:
        existing = await repo.sessions.get_by_call_sid(call_sid)
        if existing is not None:
            return Refused(None, "duplicate_webhook")
        user, _ = await repo.users.get_or_create(caller, timezone=single_time_zone(caller))
        since = self._clock() - timedelta(days=1)
        kinds = [SessionKind.WITNESS.value, SessionKind.PRACTICE.value]
        recent = await repo.sessions.count_since(user.id, since=since, kinds=kinds)
        if recent >= MAX_INBOUND_SESSIONS_PER_NUMBER_PER_DAY:
            return Refused(scripts.INBOUND_LIMIT, "inbound_limit")
        known = await repo.consents.latest(user.id, ConsentKind.CALLBACK) is not None
        token = secrets.token_urlsafe(32)
        session_id = await repo.sessions.create(
            user_id=user.id,
            call_sid=call_sid,
            kind=SessionKind.WITNESS,
            state="GREETING",
            token_hash=token_hash(token),
        )
        greeting = scripts.greeting_known(self._wake) if known else scripts.GREETING_NEW
        log_event(
            "inbound_call",
            session_id=session_id,
            call_sid=call_sid,
            kind="known" if known else "new",
        )
        return Accepted(session_id, token, greeting)

    async def begin_followup(self, *, job_id: str, call_sid: str, answered_by: str) -> Plan:
        """The follow-up call was answered. Machines get the detail-free voicemail."""
        try:
            job = await self._followups.on_answered(
                job_id=job_id, call_sid=call_sid, answered_by=answered_by
            )
            if job is None:
                return Refused(None, "unknown_job")
            if answered_by == "fax":
                return Refused(None, "fax")
            if answered_by.startswith("machine"):
                return Voicemail(scripts.VOICEMAIL)
            async with self._db.unit() as repo:
                record = await repo.promises.get(job.promise_id)
                if record is None:
                    return Refused(None, "unknown_promise")
                token = secrets.token_urlsafe(32)
                session_id = await repo.sessions.create(
                    user_id=record.user_id,
                    call_sid=call_sid,
                    kind=SessionKind.FOLLOWUP,
                    state="OPENING",
                    token_hash=token_hash(token),
                )
        except _DB_ERRORS as error:
            log_event("followup_unavailable", call_sid=call_sid, error=type(error).__name__)
            return Refused(None, "database")
        log_event("followup_answered", session_id=session_id, call_sid=call_sid, job_id=job_id)
        return Accepted(session_id, token, scripts.FOLLOWUP_OPENING)

    # ---- the WebSocket ---------------------------------------------------------------------------

    async def open(self, setup: Setup) -> tuple[LiveSession, bool] | None:
        """Check the setup message. Returns (session, is_new), or None to refuse."""
        session_id = setup.custom_parameters.get("session_id", "")
        token = setup.custom_parameters.get("token", "")
        if not setup.session_id or not session_id or not token:
            log_event("setup_rejected", reason="missing")
            return None
        try:
            async with self._db.unit() as repo:
                record = await repo.sessions.get(session_id)
                if record is None or not tokens_match(token, record.token_hash):
                    log_event("setup_rejected", reason="bad_token")
                    return None
                if record.ended_at is not None:
                    log_event("setup_rejected", session_id=session_id, reason="ended")
                    return None
                if record.relay_session_id is not None:
                    return await self._resume(repo, record, setup)
                if self._clock() - record.created_at > TOKEN_TTL:
                    log_event("setup_rejected", session_id=session_id, reason="expired_token")
                    return None
                if not await repo.sessions.bind_relay(session_id, setup.session_id):
                    log_event("setup_rejected", session_id=session_id, reason="reused_token")
                    return None
                session = await self._build(repo, record, restore=False)
        except _DB_ERRORS as error:
            log_event("setup_rejected", session_id=session_id, error=type(error).__name__)
            return None
        if session is None:
            return None
        self._live[session_id] = _Live(session, setup.session_id)
        log_event("setup", session_id=session_id, call_sid=record.call_sid, kind=record.kind.value)
        return session, True

    async def _resume(
        self, repo: Repositories, record: SessionRecord, setup: Setup
    ) -> tuple[LiveSession, bool] | None:
        """The token was used before: only a reconnect of the same relay session may reuse it."""
        if record.relay_session_id != setup.session_id or not setup.is_reconnect:
            log_event("setup_rejected", session_id=record.id, reason="reused_token")
            return None
        live = self._live.get(record.id)
        if live is not None:
            if live.session.attached:
                log_event("setup_rejected", session_id=record.id, reason="already_attached")
                return None
            if live.expiry is not None:
                live.expiry.cancel()
                live.expiry = None
            log_event(
                "setup",
                session_id=record.id,
                call_sid=record.call_sid,
                connection_type="reconnect",
                reconnect_attempt=setup.reconnect_attempt,
            )
            return live.session, False
        # The process restarted: rebuild from Postgres. The transcript is gone by design.
        session = await self._build(repo, record, restore=True)
        if session is None:
            return None
        self._live[record.id] = _Live(session, setup.session_id)
        log_event(
            "setup", session_id=record.id, call_sid=record.call_sid, connection_type="restored"
        )
        return session, True

    async def _build(
        self, repo: Repositories, record: SessionRecord, *, restore: bool
    ) -> LiveSession | None:
        if record.kind is SessionKind.FOLLOWUP:
            return await self._build_followup(repo, record)
        return await self._build_witness(repo, record, restore=restore)

    def _context(self, record: SessionRecord, greeting: str) -> SessionContext:
        context = SessionContext(
            session_id=record.id,
            call_sid=record.call_sid,
            greeting=greeting,
            voices=self._settings.voices,
            finalize=partial(self._finalize, record.id),
            ticks=self._ticks,
            clock=self._clock,
        )
        if self._speech_seconds is not None:
            return replace(context, speech_seconds=self._speech_seconds)
        return context

    async def _build_witness(
        self, repo: Repositories, record: SessionRecord, *, restore: bool
    ) -> LiveSession | None:
        user = await repo.users.get(record.user_id)
        if user is None:
            return None
        known = await repo.consents.latest(user.id, ConsentKind.CALLBACK) is not None
        zone = zone_of(user.timezone)
        machine = SessionMachine(
            SessionConfig(
                wake_phrases=self._settings.wake_phrases,
                zone=zone or UTC,  # only for reading dates; scheduling waits for a real zone
                known_caller=known,
                needs_time_zone=zone is None,
                max_session_seconds=self._settings.max_session_seconds,
            )
        )
        promises = await repo.promises.list_for_session(record.id) if restore else []
        if restore:
            machine.restore(
                promises,
                announced=record.announced_at is not None,
                practice=record.kind is SessionKind.PRACTICE,
            )
        greeting = scripts.greeting_known(self._wake) if known else scripts.GREETING_NEW
        db = self._db
        extractor = self._extractor
        clock = self._clock
        ticks = self._ticks

        def make_pipeline(
            on_notes: NotesCallback, on_objection: ObjectionCallback
        ) -> ExtractionPipeline:
            return ExtractionPipeline(
                extractor=extractor,
                store=PromiseStore(db, session_id=record.id, user_id=user.id),
                on_notes=on_notes,
                on_objection=on_objection,
                zone_name=user.timezone,
                session_id=record.id,
                initial=promises,
                clock=clock,
                ticks=ticks,
            )

        return WitnessSession(
            self._context(record, "" if restore else greeting),
            machine=machine,
            user_id=user.id,
            db=db,
            consent=self._consent,
            followups=self._followups,
            make_pipeline=make_pipeline,
        )

    async def _build_followup(
        self, repo: Repositories, record: SessionRecord
    ) -> LiveSession | None:
        job = await repo.jobs.get_by_call_sid(record.call_sid)
        if job is None or job.status not in ACTIVE_JOB_STATUSES:
            return None
        promise_record = await repo.promises.get(job.promise_id)
        user = await repo.users.get(record.user_id)
        zone = zone_of(user.timezone if user else None)
        if promise_record is None or user is None or zone is None:
            return None
        now = self._clock()
        siblings = await repo.promises.list_for_session(promise_record.session_id)
        requirement = next(
            (
                p
                for p in siblings
                if p.kind is Kind.REQUIREMENT and p.is_open and p.due_at and p.due_at > now
            ),
            None,
        )
        machine = FollowupMachine(
            FollowupConfig(
                wake_phrases=self._settings.wake_phrases,
                zone=zone,
                promise=promise_record.promise,
                requirement=requirement,
                call_day=spoken_day(
                    promise_record.created_at.astimezone(zone), now=now.astimezone(zone)
                ),
                kind=job.kind if job.kind is not JobKind.PRACTICE else JobKind.CHECK,
                reverse_merge=self._settings.reverse_merge,
                max_session_seconds=self._settings.max_session_seconds,
            )
        )
        return FollowupSession(
            self._context(record, scripts.FOLLOWUP_OPENING),
            machine=machine,
            user_id=user.id,
            promise_id=promise_record.promise.id,
            consent=self._consent,
            followups=self._followups,
        )

    def detach(self, session: LiveSession) -> None:
        """The WebSocket closed. Keep the session briefly in case Twilio reconnects."""
        session.detach()
        live = self._live.get(session.session_id)
        if live is None or live.finalized:
            return
        loop = asyncio.get_running_loop()
        live.expiry = loop.call_later(self._resume_window, self._expire, session.session_id)

    def _expire(self, session_id: str) -> None:
        """No reconnect arrived within the resume window."""
        task = asyncio.create_task(self._finalize(session_id, "disconnected"))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # ---- ending ----------------------------------------------------------------------------------

    async def call_ended(self, call_sid: str, reason: str) -> None:
        """Twilio reports the call or relay session ended (connect-action or status callback)."""
        for session_id, live in list(self._live.items()):
            if live.session.call_sid == call_sid and not live.finalized:
                await live.session.dispatch(HungUp())
                await self._finalize(session_id, reason)

    async def _finalize(self, session_id: str, reason: str) -> None:
        """Runs once per session: close it, record the end, and schedule follow-ups."""
        live = self._live.get(session_id)
        if live is None or live.finalized:
            return
        live.finalized = True
        if live.expiry is not None:
            live.expiry.cancel()
        await live.session.close()
        self._live.pop(session_id, None)
        try:
            async with self._db.unit() as repo:
                first = await repo.sessions.end(session_id, reason=reason, at=self._clock())
            witnessed = (
                isinstance(live.session, WitnessSession) and not live.session.machine.is_practice
            )
            if first and witnessed and reason != "objection":
                await self._followups.schedule_for_session(session_id)
        except _DB_ERRORS as error:
            log_event("finalize_failed", session_id=session_id, error=type(error).__name__)
        log_event("session_ended", session_id=session_id, reason=reason)

    async def close_all(self) -> None:
        for session_id in list(self._live):
            with contextlib.suppress(Exception):
                await self._finalize(session_id, "shutdown")
