import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from app.config import Settings
from app.db.crypto import FieldCipher, PhoneHasher
from app.db.database import Database
from app.db.models import Base

# "hey marigold" is the example wake phrase used in AGENTS.md section 11. Tests only.
WAKE = "hey marigold"
HOST = "example.test"
AUTH_TOKEN = "test-auth-token"
HASH_KEY = "test-phone-hash-key-that-is-long-enough"
FERNET_KEY = Fernet.generate_key().decode()
# A fictional US number (555 numbers are reserved for fiction) in New York, which has one zone.
CALLER = "+12125550100"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def make_settings(database_url: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "test",
        "public_host": HOST,
        "database_url": database_url,
        "twilio_auth_token": AUTH_TOKEN,
        "wake_phrase": WAKE,
        "wake_aliases": "hey mary gold",
        "phone_hash_key": HASH_KEY,
        "field_encryption_key": FERNET_KEY,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def settings(database_url: str) -> Settings:
    return make_settings(database_url)


def new_database(url: str) -> Database:
    return Database(url, cipher=FieldCipher(FERNET_KEY), hasher=PhoneHasher(HASH_KEY))


async def create_database(url: str) -> Database:
    database = new_database(url)
    async with database.engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    return database


def prepare_schema(url: str) -> None:
    """Create tables from synchronous code. The engine is disposed, so no connection is left
    bound to this short-lived event loop."""

    async def prepare() -> None:
        database = await create_database(url)
        await database.dispose()

    asyncio.run(prepare())


@pytest.fixture
async def db(database_url: str) -> AsyncIterator[Database]:
    database = await create_database(database_url)
    yield database
    await database.dispose()


@pytest.fixture
async def pg_db() -> AsyncIterator[Database]:
    """A real Postgres, for tests of row locking. Skipped unless TEST_DATABASE_URL is set."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    database = await create_database(url)
    yield database
    await database.dispose()
