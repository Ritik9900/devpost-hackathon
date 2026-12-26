"""Settings from the environment. Missing or malformed values fail at start-up, not mid-call."""

from functools import cached_property
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"
    public_host: str
    twilio_auth_token: SecretStr
    wake_phrase: str
    wake_aliases: str = ""
    witness_voice: str | None = None
    max_session_minutes: int = 20
    # Milestone 0 only: which speech setup from AGENTS.md section 7.3 to try.
    speech_setup: Literal["A", "B", "C"] = "A"

    @field_validator("public_host")
    @classmethod
    def _host_only(cls, value: str) -> str:
        value = value.strip()
        if not value or "://" in value or "/" in value:
            raise ValueError(
                "PUBLIC_HOST must be a bare host: no scheme, no path, no trailing slash"
            )
        return value

    @field_validator("wake_phrase")
    @classmethod
    def _wake_phrase_set(cls, value: str) -> str:
        value = value.strip()
        if not value or "{{" in value:
            raise ValueError("WAKE_PHRASE must be set by the owner")
        return value

    @field_validator("witness_voice")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None

    @cached_property
    def wake_phrases(self) -> tuple[str, ...]:
        aliases = [a.strip() for a in self.wake_aliases.split(",") if a.strip()]
        return (self.wake_phrase, *aliases)
