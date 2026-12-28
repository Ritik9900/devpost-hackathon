"""create_app(): wiring only."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI

from app.api import health, relay_ws, voice_followup, voice_inbound, voice_status
from app.api.deps import Services
from app.config import Settings
from app.db.crypto import FieldCipher, PhoneHasher
from app.db.database import Database
from app.integrations.llm.base import Extractor
from app.integrations.llm.factory import build_extractor
from app.integrations.twilio.security import TwilioSignature
from app.observability.log import configure_logging
from app.services.consent import ConsentService
from app.services.followups import CallPolicy, FollowupService
from app.services.live_session import Voices
from app.services.sessions import SessionManager, SessionSettings


def build_database(settings: Settings) -> Database:
    return Database(
        settings.database_url,
        cipher=FieldCipher(settings.field_encryption_key.get_secret_value()),
        hasher=PhoneHasher(settings.phone_hash_key.get_secret_value()),
    )


def build_followups(settings: Settings, db: Database) -> FollowupService:
    return FollowupService(
        db,
        CallPolicy(
            callbacks_enabled=settings.callbacks_enabled,
            allowed_countries=settings.callback_countries,
            max_daily_calls=settings.max_daily_calls,
            practice_delay=timedelta(seconds=settings.practice_followup_seconds),
        ),
    )


def create_app(
    settings: Settings | None = None,
    *,
    db: Database | None = None,
    extractor: Extractor | None = None,
) -> FastAPI:
    configure_logging()
    cfg = settings or Settings()  # values come from the environment
    database = db or build_database(cfg)
    llm = extractor if extractor is not None else build_extractor(cfg)
    followups = build_followups(cfg, database)
    sessions = SessionManager(
        db=database,
        settings=SessionSettings(
            wake_phrases=cfg.wake_phrases,
            voices=Voices(witness=cfg.witness_voice, practice_rep=cfg.practice_rep_voice),
            max_session_seconds=cfg.max_session_minutes * 60,
            reverse_merge=cfg.reverse_merge_enabled,
        ),
        extractor=llm,
        consent=ConsentService(database),
        followups=followups,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        await sessions.close_all()
        if llm is not None:
            await llm.aclose()
        await database.dispose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.services = Services(
        settings=cfg,
        signature=TwilioSignature(cfg.twilio_auth_token.get_secret_value(), cfg.public_host),
        db=database,
        sessions=sessions,
        followups=followups,
    )
    for module in (health, voice_inbound, voice_followup, voice_status, relay_ws):
        app.include_router(module.router)
    return app
