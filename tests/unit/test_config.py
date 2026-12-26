import pytest
from pydantic import ValidationError

from app.config import Settings


def _make(**overrides: str) -> Settings:
    values = {"public_host": "h.test", "twilio_auth_token": "t", "wake_phrase": "hey marigold"}
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg, arg-type]


@pytest.mark.parametrize("host", ["https://h.test", "h.test/", "h.test/path", ""])
def test_host_must_be_bare(host: str) -> None:
    with pytest.raises(ValidationError):
        _make(public_host=host)


def test_placeholder_wake_phrase_rejected() -> None:
    with pytest.raises(ValidationError):
        _make(wake_phrase="{{WAKE_PHRASE}}")


def test_aliases_parsed() -> None:
    s = _make(wake_aliases=" hey mary gold, ,hay marigold ")
    assert s.wake_phrases == ("hey marigold", "hey mary gold", "hay marigold")
