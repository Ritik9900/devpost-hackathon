"""Shared objects for the API, built once in `create_app`."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings
from app.db.database import Database
from app.integrations.twilio.security import TwilioSignature
from app.services.followups import FollowupService
from app.services.sessions import SessionManager


@dataclass
class Services:
    settings: Settings
    signature: TwilioSignature
    db: Database
    sessions: SessionManager
    followups: FollowupService


def services(request: Request) -> Services:
    result: Services = request.app.state.services
    return result


ServicesDep = Annotated[Services, Depends(services)]
