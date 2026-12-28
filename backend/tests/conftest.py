import pytest

from app.config import Settings

# "hey marigold" is the example wake phrase used in AGENTS.md section 11. Tests only.
WAKE = "hey marigold"
HOST = "example.test"
AUTH_TOKEN = "test-auth-token"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        public_host=HOST,
        twilio_auth_token=AUTH_TOKEN,
        wake_phrase=WAKE,
        wake_aliases="hey mary gold",
    )
