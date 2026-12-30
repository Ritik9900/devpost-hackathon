"""create_app(): wiring only."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    health,
    relay_ws,
    sim_stream,
    voice_followup,
    voice_inbound,
    voice_status,
    witness_stream,
)
from app.api.deps import Services
from app.api.web import access as access_api
from app.api.web import admin as admin_api
from app.api.web import auth as auth_api
from app.api.web import calls as calls_api
from app.api.web import promises as promises_api
from app.api.web import voice as voice_api
from app.config import Settings, load_settings
from app.db.crypto import FieldCipher, PhoneHasher
from app.db.database import Database
from app.integrations.gemini.live import GeminiVoices, VoiceAgents
from app.integrations.llm.base import Extractor
from app.integrations.llm.factory import build_extractor
from app.integrations.twilio.calls import TwilioCalls, rest_client
from app.integrations.twilio.conference import TwilioConferences
from app.integrations.twilio.security import TwilioSignature
from app.observability.log import configure_logging, log_event
from app.services.accounts import Accounts
from app.services.consent import ConsentService
from app.services.events import EventBus
from app.services.followups import CallPolicy, FollowupService
from app.services.live_session import Voices
from app.services.sessions import SessionManager, SessionSettings
from app.services.simulation import Conferences, Numbers, SimSettings, SimulationService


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


def build_simulation(
    settings: Settings, db: Database, bus: EventBus, conferences: Conferences | None
) -> SimulationService | None:
    """Test calls need Gemini, both simulated numbers and Twilio REST access."""
    rest = settings.twilio_rest()
    if not settings.simulation_ready or (conferences is None and rest is None):
        return None
    if conferences is None and rest is not None:
        conferences = TwilioConferences(
            rest_client(
                account_sid=rest.account_sid, api_key=rest.api_key, api_secret=rest.api_secret
            )
        )
    witness = settings.twilio_phone_number
    if not (witness and settings.sim_rep_number and settings.sim_customer_number):
        return None
    return SimulationService(
        db=db,
        bus=bus,
        conferences=conferences,
        numbers=Numbers(
            witness=witness, company=settings.sim_rep_number, customer=settings.sim_customer_number
        ),
        settings=SimSettings(
            wake_phrase=settings.wake_phrase,
            company_voice=settings.sim_rep_voice,
            customer_voice=settings.sim_customer_voice,
            allowed_callers=settings.sim_allowed_caller_set,
            max_call_seconds=settings.sim_max_call_seconds,
            daily_limit=settings.sim_daily_test_calls,
            account_daily_limit=settings.account_daily_test_calls,
        ),
    )


def create_app(
    settings: Settings | None = None,
    *,
    db: Database | None = None,
    extractor: Extractor | None = None,
    voices: VoiceAgents | None = None,
    conferences: Conferences | None = None,
    calls: TwilioCalls | None = None,
) -> FastAPI:
    configure_logging()
    cfg = settings or load_settings()  # values come from the environment
    database = db or build_database(cfg)
    llm = extractor if extractor is not None else build_extractor(cfg)
    bus = EventBus()
    followups = build_followups(cfg, database)
    rest = cfg.twilio_rest()
    if calls is None and rest is not None:
        client = rest_client(
            account_sid=rest.account_sid, api_key=rest.api_key, api_secret=rest.api_secret
        )
        calls = TwilioCalls(client, host=cfg.public_host, from_number=rest.phone_number)
    simulation = build_simulation(cfg, database, bus, conferences)
    if voices is None and cfg.gemini_api_key and cfg.gemini_live_model:
        # The witness's voice and the simulated people on the test numbers.
        voices = GeminiVoices(
            api_key=cfg.gemini_api_key.get_secret_value(), model=cfg.gemini_live_model
        )
    if cfg.witness_voice_engine == "gemini" and voices is None:
        log_event("witness_voice_fallback", reason="gemini_not_configured")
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
        bus=bus,
        simulation=simulation,
        sim_customer_number=cfg.sim_customer_number,
    )
    if simulation is not None:
        simulation.attach_sessions(sessions)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        if simulation is not None:
            await simulation.close()
        await sessions.close_all()
        if llm is not None:
            await llm.aclose()
        await database.dispose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    if cfg.origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type", "X-Requested-With"],
        )
    app.state.services = Services(
        settings=cfg,
        signature=TwilioSignature(cfg.twilio_auth_token.get_secret_value(), cfg.public_host),
        db=database,
        sessions=sessions,
        followups=followups,
        bus=bus,
        accounts=Accounts(
            database, admin_emails=cfg.admin_email_set, session_days=cfg.session_days
        ),
        simulation=simulation,
        voices=voices,
        calls=calls,
        twilio_rest=rest,
    )
    routers = (
        health,
        voice_inbound,
        voice_followup,
        voice_status,
        relay_ws,
        witness_stream,
        sim_stream,
        auth_api,
        voice_api,
        calls_api,
        promises_api,
        access_api,
        admin_api,
    )
    for module in routers:
        app.include_router(module.router)
    return app
