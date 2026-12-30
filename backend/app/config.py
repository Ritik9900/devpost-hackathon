"""Settings from the environment. Missing or malformed values fail at start-up, not mid-call."""

from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Environments where the app may run without an LLM, for spikes, replays and tests.
_DEV_ENVS = frozenset({"local", "test"})


@dataclass(frozen=True, slots=True)
class TwilioRest:
    account_sid: str
    api_key: str
    api_secret: str
    phone_number: str


class Settings(BaseSettings):
    # Blank values in .env count as unset, so .env.example can be copied as it is.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    app_env: str = "local"
    public_host: str
    database_url: str

    twilio_auth_token: SecretStr
    twilio_account_sid: str | None = None
    twilio_api_key: str | None = None
    twilio_api_secret: SecretStr | None = None
    twilio_phone_number: str | None = None
    twilio_memory_store_id: str | None = None

    llm_provider: Literal["anthropic"] | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    # Not every model accepts an effort level. Leave blank for those.
    llm_effort: Literal["low", "medium", "high"] | None = None

    wake_phrase: str
    wake_aliases: str = ""
    witness_voice: str | None = None
    practice_rep_voice: str | None = None

    phone_hash_key: SecretStr
    field_encryption_key: SecretStr

    allowed_callback_countries: str = "US,CA"
    practice_followup_seconds: int = 60
    max_session_minutes: int = 20
    max_daily_calls: int = 100
    callbacks_enabled: bool = True  # kill switch
    # Who carries the witness's voice. gemini: Gemini Live over Twilio Media Streams (the state
    # machine still decides every word). relay: Conversation Relay. Gemini needs the two values
    # below; without them the witness falls back to relay.
    witness_voice_engine: Literal["gemini", "relay"] = "gemini"
    gemini_witness_voice: str = "Fola"  # a prebuilt Gemini voice name

    # Gemini Live speech-to-speech for the two simulated humans on the test numbers.
    gemini_api_key: SecretStr | None = None
    gemini_live_model: str | None = None  # the docs recommend gemini-live-1 (December 2026)
    sim_rep_number: str | None = None  # a fictional company representative answers here
    sim_customer_number: str | None = None  # a fictional customer answers here
    sim_rep_voice: str = "Kore"  # Gemini prebuilt voice names
    sim_customer_voice: str = "Zephyr"
    # Besides our own numbers, who may call the simulated numbers directly (comma-separated E.164).
    sim_allowed_callers: str = ""
    sim_max_call_seconds: int = 600
    sim_daily_test_calls: int = 30  # across all accounts
    account_daily_test_calls: int = 5

    # Web accounts and the browser.
    admin_emails: str = ""  # comma-separated; these accounts see the dashboard
    frontend_origins: str = ""  # comma-separated, for CORS when the site is on another origin
    session_cookie_secure: bool = True
    session_days: int = 7
    twilio_twiml_app_sid: str | None = None  # the TwiML App the browser calls through

    # F15 depends on the milestone 0 reverse-merge test (AGENTS.md 4.5). Off until it passes.
    reverse_merge_enabled: bool = False
    # Milestone 0 speech comparison (AGENTS.md 7.3): A, B or C.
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

    @field_validator("field_encryption_key")
    @classmethod
    def _fernet_key(cls, value: SecretStr) -> SecretStr:
        try:
            Fernet(value.get_secret_value().encode())
        except (ValueError, TypeError) as error:
            raise ValueError("FIELD_ENCRYPTION_KEY must be a Fernet key") from error
        return value

    @field_validator("phone_hash_key")
    @classmethod
    def _long_hash_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("PHONE_HASH_KEY must be at least 32 characters")
        return value

    @model_validator(mode="after")
    def _llm_complete(self) -> "Settings":
        if self.llm_provider is None:
            if self.app_env not in _DEV_ENVS:
                raise ValueError("LLM_PROVIDER is required outside local and test")
            return self
        if not self.llm_model or self.llm_api_key is None:
            raise ValueError("LLM_MODEL and LLM_API_KEY are required when LLM_PROVIDER is set")
        return self

    @cached_property
    def wake_phrases(self) -> tuple[str, ...]:
        aliases = [a.strip() for a in self.wake_aliases.split(",") if a.strip()]
        return (self.wake_phrase, *aliases)

    @cached_property
    def callback_countries(self) -> frozenset[str]:
        return frozenset(
            c.strip().upper() for c in self.allowed_callback_countries.split(",") if c.strip()
        )

    @cached_property
    def admin_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.admin_emails.split(",") if e.strip())

    @cached_property
    def origins(self) -> tuple[str, ...]:
        return tuple(o.strip().rstrip("/") for o in self.frontend_origins.split(",") if o.strip())

    @cached_property
    def sim_allowed_caller_set(self) -> frozenset[str]:
        return frozenset(c.strip() for c in self.sim_allowed_callers.split(",") if c.strip())

    @property
    def gemini_ready(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_live_model)

    @property
    def witness_on_gemini(self) -> bool:
        return self.witness_voice_engine == "gemini" and self.gemini_ready

    @property
    def simulation_ready(self) -> bool:
        """The two simulated numbers can answer: Gemini and both numbers are configured."""
        return bool(
            self.gemini_api_key
            and self.gemini_live_model
            and self.sim_rep_number
            and self.sim_customer_number
        )

    def twilio_rest(self) -> TwilioRest | None:
        """Credentials for REST calls, or None if any is missing."""
        if not (
            self.twilio_account_sid
            and self.twilio_api_key
            and self.twilio_api_secret
            and self.twilio_phone_number
        ):
            return None
        return TwilioRest(
            account_sid=self.twilio_account_sid,
            api_key=self.twilio_api_key,
            api_secret=self.twilio_api_secret.get_secret_value(),
            phone_number=self.twilio_phone_number,
        )


def load_settings(env_file: str | None = ".env") -> Settings:
    """Settings from the environment, or a clear exit naming each problem.

    Pydantic's own message repeats the values it was given, and those include secrets, so it
    must never reach the logs (AGENTS.md section 2, rule 7). This names only the setting.
    """
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        issues = error.errors(include_url=False, include_input=False, include_context=False)
        problems = []
        for issue in issues:
            name = ".".join(str(part) for part in issue["loc"]).upper() or "SETTINGS"
            problems.append(f"  {name}: {issue['msg']}")
        raise SystemExit("Settings are missing or invalid:\n" + "\n".join(problems)) from None
