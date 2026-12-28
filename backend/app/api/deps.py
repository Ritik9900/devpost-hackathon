from dataclasses import dataclass

from fastapi import Request

from app.config import Settings
from app.integrations.twilio.security import TwilioSignature
from app.services.sessions import SessionRegistry


@dataclass
class Services:
    settings: Settings
    signature: TwilioSignature
    sessions: SessionRegistry


def services(request: Request) -> Services:
    result: Services = request.app.state.services
    return result
