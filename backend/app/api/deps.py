"""Shared objects for the API, built once in `create_app`."""

from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, TwilioRest
from app.db.database import Database
from app.integrations.gemini.live import VoiceAgents
from app.integrations.twilio.calls import TwilioCalls
from app.integrations.twilio.security import TwilioSignature
from app.services.accounts import Accounts
from app.services.events import EventBus
from app.services.followups import FollowupService
from app.services.sessions import SessionManager
from app.services.simulation import SimulationService
from app.services.throttle import Throttle


@dataclass
class Throttles:
    """Per-IP and per-key limits for the public web endpoints."""

    log_in: Throttle = field(default_factory=lambda: Throttle(limit=10, per_seconds=900))
    sign_up: Throttle = field(default_factory=lambda: Throttle(limit=5, per_seconds=3600))
    code_by_ip: Throttle = field(default_factory=lambda: Throttle(limit=5, per_seconds=3600))
    code_by_phone: Throttle = field(default_factory=lambda: Throttle(limit=3, per_seconds=86400))
    verify: Throttle = field(default_factory=lambda: Throttle(limit=10, per_seconds=900))
    call_now: Throttle = field(default_factory=lambda: Throttle(limit=3, per_seconds=600))


@dataclass
class Services:
    settings: Settings
    signature: TwilioSignature
    db: Database
    sessions: SessionManager
    followups: FollowupService
    bus: EventBus
    accounts: Accounts
    simulation: SimulationService | None = None
    voices: VoiceAgents | None = None
    calls: TwilioCalls | None = None
    twilio_rest: TwilioRest | None = None
    throttles: Throttles = field(default_factory=Throttles)


def services(request: Request) -> Services:
    result: Services = request.app.state.services
    return result


ServicesDep = Annotated[Services, Depends(services)]
