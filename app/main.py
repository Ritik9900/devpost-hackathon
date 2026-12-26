"""create_app(): wiring only."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health, relay_ws, voice_inbound, voice_status
from app.api.deps import Services
from app.config import Settings
from app.domain import scripts
from app.integrations.twilio.security import TwilioSignature
from app.observability.log import configure_logging
from app.services.sessions import SessionRegistry
from app.services.spike_session import SpikeSession


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    cfg = settings or Settings()  # type: ignore[call-arg]  # values come from the environment

    def make_session(session_id: str, call_sid: str) -> SpikeSession:
        return SpikeSession(
            session_id=session_id,
            call_sid=call_sid,
            wake_phrases=cfg.wake_phrases,
            greeting=scripts.spike_greeting(cfg.wake_phrase),
            max_session_seconds=cfg.max_session_minutes * 60,
        )

    sessions = SessionRegistry(make_session)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        sessions.close_all()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.services = Services(
        settings=cfg,
        signature=TwilioSignature(cfg.twilio_auth_token.get_secret_value(), cfg.public_host),
        sessions=sessions,
    )
    for module in (health, voice_inbound, voice_status, relay_ws):
        app.include_router(module.router)
    return app
