from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings
from tests.conftest import make_settings

URL = "sqlite+aiosqlite:///unused.db"


def _make(**overrides: object) -> Settings:
    return make_settings(URL, **overrides)


@pytest.mark.parametrize("host", ["https://h.test", "h.test/", "h.test/path", " "])
def test_host_must_be_bare(host: str) -> None:
    with pytest.raises(ValidationError):
        _make(public_host=host)


def test_placeholder_wake_phrase_rejected() -> None:
    with pytest.raises(ValidationError):
        _make(wake_phrase="{{WAKE_PHRASE}}")


def test_aliases_parsed() -> None:
    s = _make(wake_aliases=" hey mary gold, ,hay marigold ")
    assert s.wake_phrases == ("hey marigold", "hey mary gold", "hay marigold")


def test_bad_encryption_key_rejected() -> None:
    with pytest.raises(ValidationError):
        _make(field_encryption_key="not-a-fernet-key")


def test_short_hash_key_rejected() -> None:
    with pytest.raises(ValidationError):
        _make(phone_hash_key="short")


def test_llm_required_outside_local_and_test() -> None:
    with pytest.raises(ValidationError):
        _make(app_env="production")
    with pytest.raises(ValidationError):
        _make(llm_provider="anthropic")  # model and key missing
    configured = _make(
        app_env="production", llm_provider="anthropic", llm_model="m", llm_api_key="k"
    )
    assert configured.llm_provider == "anthropic"


def test_callback_countries() -> None:
    assert _make(allowed_callback_countries="us, ca").callback_countries == {"US", "CA"}


def test_twilio_rest_needs_every_value() -> None:
    assert _make().twilio_rest() is None
    rest = _make(
        twilio_account_sid="AC1",
        twilio_api_key="SK1",
        twilio_api_secret="s",
        twilio_phone_number="+1",
    ).twilio_rest()
    assert rest is not None and rest.api_secret == "s"


def test_invalid_settings_exit_without_repeating_values(monkeypatch: pytest.MonkeyPatch) -> None:
    # Pydantic's message would repeat these values; the exit message must name the setting only.
    secret = "sk-" + "visible-only-if-leaked"
    monkeypatch.setenv("LLM_API_KEY", secret)
    monkeypatch.setenv("PUBLIC_HOST", "https://" + secret)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    with pytest.raises(SystemExit) as exit_info:
        load_settings(env_file=None)
    message = str(exit_info.value)
    assert "PUBLIC_HOST: Value error, PUBLIC_HOST must be a bare host" in message
    assert "TWILIO_AUTH_TOKEN: Field required" in message
    assert secret not in message
    assert exit_info.value.__cause__ is None and exit_info.value.__suppress_context__


def test_env_example_has_no_inline_comments() -> None:
    # Docker Compose reads "KEY=   # note" as the value "# note", unlike python-dotenv.
    example = Path(__file__).parents[2] / ".env.example"
    settings = [line for line in example.read_text().splitlines() if line[:1].isalpha()]
    assert settings, "no settings found"
    assert [line for line in settings if "#" in line] == []
