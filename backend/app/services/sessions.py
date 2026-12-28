"""Single-use session tokens and live sessions kept briefly for reconnects (AGENTS.md 7.4).

In memory only, which is why the app runs as one `api` instance.
"""

import asyncio
import hashlib
import secrets
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.observability.log import log_event
from app.services.spike_session import SpikeSession

SessionFactory = Callable[[str, str], SpikeSession]


@dataclass
class _Token:
    session_id: str
    call_sid: str
    expires_at: float
    relay_session_id: str | None = None


@dataclass
class _Live:
    session: SpikeSession
    detached_at: float | None = None
    expiry: asyncio.TimerHandle | None = None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SessionRegistry:
    def __init__(
        self,
        factory: SessionFactory,
        *,
        token_ttl_seconds: float = 300,
        resume_window_seconds: float = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._factory = factory
        self._token_ttl = token_ttl_seconds
        self._resume_window = resume_window_seconds
        self._clock = clock
        self._tokens: dict[str, _Token] = {}
        self._live: dict[str, _Live] = {}

    def issue(self, call_sid: str) -> tuple[str, str]:
        """Return (session_id, token) for a new inbound call."""
        now = self._clock()
        for key in [k for k, t in self._tokens.items() if t.expires_at < now]:
            del self._tokens[key]
        session_id = uuid.uuid4().hex
        token = secrets.token_urlsafe(32)
        self._tokens[_hash(token)] = _Token(session_id, call_sid, now + self._token_ttl)
        return session_id, token

    def open_or_resume(self, setup: dict[str, Any]) -> SpikeSession | None:
        """Check the setup message. Returns None for a wrong type, or a bad or reused token."""
        if setup.get("type") != "setup":
            log_event("setup_rejected", reason="not_setup")
            return None
        relay_id = str(setup.get("sessionId") or "")
        params = setup.get("customParameters") or {}
        token = self._tokens.get(_hash(str(params.get("token") or "")))
        if not relay_id or token is None or token.session_id != params.get("session_id"):
            log_event("setup_rejected", reason="bad_token")
            return None

        if token.relay_session_id is None:
            if token.expires_at < self._clock():
                log_event("setup_rejected", reason="expired_token")
                return None
            token.relay_session_id = relay_id
            session = self._factory(token.session_id, token.call_sid)
            self._live[relay_id] = _Live(session)
            log_event("setup", session_id=token.session_id, call_sid=token.call_sid)
            return session

        # The token was used before: only a reconnect for the same relay session may reuse it.
        live = self._live.get(relay_id)
        if (
            token.relay_session_id != relay_id
            or setup.get("connectionType") != "reconnect"
            or live is None
            or live.detached_at is None
        ):
            log_event("setup_rejected", reason="reused_token")
            return None
        if live.expiry is not None:
            live.expiry.cancel()
        live.detached_at = None
        live.expiry = None
        log_event(
            "setup",
            session_id=token.session_id,
            call_sid=token.call_sid,
            connection_type="reconnect",
            reconnect_attempt=setup.get("reconnectAttempt"),
        )
        return live.session

    def detach(self, session: SpikeSession) -> None:
        """Keep the session for the resume window in case Twilio reconnects."""
        session.detach()
        for relay_id, live in self._live.items():
            if live.session is session:
                live.detached_at = self._clock()
                loop = asyncio.get_running_loop()
                live.expiry = loop.call_later(self._resume_window, self._expire, relay_id)
                return

    def _expire(self, relay_id: str) -> None:
        live = self._live.get(relay_id)
        if live is not None and live.detached_at is not None:
            live.session.close()
            del self._live[relay_id]

    def close_all(self) -> None:
        for live in self._live.values():
            if live.expiry is not None:
                live.expiry.cancel()
            live.session.close()
        self._live.clear()
