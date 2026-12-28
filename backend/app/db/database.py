"""Engine, sessions and the unit of work."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.crypto import FieldCipher, PhoneHasher
from app.db.models import utcnow
from app.db.repositories import Clock, Repositories


def async_url(url: str) -> str:
    """Hosts often give postgres:// URLs; SQLAlchemy needs the async driver named."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :]
    return url


class Database:
    def __init__(
        self, url: str, *, cipher: FieldCipher, hasher: PhoneHasher, clock: Clock = utcnow
    ) -> None:
        url = async_url(url)
        self.is_sqlite = url.startswith("sqlite")
        options: dict[str, Any] = {} if self.is_sqlite else {"pool_pre_ping": True}
        self.engine = create_async_engine(url, **options)
        if self.is_sqlite:
            # SQLite enforces foreign keys, and so cascading deletes, only when asked.
            @event.listens_for(self.engine.sync_engine, "connect")
            def _foreign_keys(connection: Any, _record: Any) -> None:
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        self._sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self._cipher = cipher
        self._hasher = hasher
        self._clock = clock  # stamps created_at and updated_at

    @asynccontextmanager
    async def unit(self) -> AsyncGenerator[Repositories]:
        """One transaction: committed on success, rolled back on any error."""
        async with self._sessions() as session, session.begin():
            yield Repositories(session, cipher=self._cipher, hasher=self._hasher, clock=self._clock)

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession]:
        async with self._sessions() as session, session.begin():
            yield session

    async def ping(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self.engine.dispose()
