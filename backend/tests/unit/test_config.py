import pytest
from pydantic import ValidationError

from app.config import Settings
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
