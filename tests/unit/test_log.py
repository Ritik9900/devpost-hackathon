import pytest

from app.observability.log import log_event


def test_content_fields_are_refused() -> None:
    for field in ("text", "voicePrompt", "from_number", "token", "reference"):
        with pytest.raises(ValueError):
            log_event("x", **{field: "secret"})


def test_allowed_fields_pass() -> None:
    log_event("x", session_id="s", word_count=3, last=True)
