"""Retention clean-up and the optional Conversation Memory sync (AGENTS.md 7.6 and 9)."""

from dataclasses import dataclass
from datetime import timedelta

from app.db.database import Database
from app.domain.promise import Promise, Status
from app.integrations.twilio.memory import ConversationMemory, MemoryRateLimited, MemoryStoreError
from app.observability.log import log_event
from app.services.clock import WallClock, utc_now

PRACTICE_RETENTION = timedelta(hours=24)
CLOSED_RETENTION = timedelta(days=90)
MEMORY_SYNCED = "memory_synced"
MEMORY_BATCH = 10

_OUTCOME_WORDS = {Status.KEPT: "kept", Status.PARTIAL: "partly kept", Status.BROKEN: "not kept"}


def memory_sentence(promise: Promise) -> str:
    """A minimal sentence: no reference numbers, names, amounts, or health or access details."""
    company = promise.company or "A company"
    outcome = _OUTCOME_WORDS.get(promise.status, "checked")
    return f"{company} promised a {promise.action.value}; it was {outcome}."


@dataclass(frozen=True, slots=True)
class CleanupResult:
    practice_sessions: int
    closed_promises: int


class Housekeeping:
    def __init__(
        self, db: Database, memory: ConversationMemory | None, *, clock: WallClock = utc_now
    ) -> None:
        self._db = db
        self._memory = memory
        self._clock = clock

    async def cleanup(self) -> CleanupResult:
        """Practice data after 24 hours; other promises 90 days after they close."""
        now = self._clock()
        async with self._db.unit() as repo:
            practice = await repo.sessions.delete_practice_before(now - PRACTICE_RETENTION)
            closed = await repo.promises.delete_closed_before(now - CLOSED_RETENTION)
        if practice or closed:
            log_event("retention", count=practice + closed)
        return CleanupResult(practice, closed)

    async def sync_memory(self) -> int:
        """Copy finished promises to Conversation Memory. Returns how many were saved."""
        if self._memory is None:
            return 0
        saved = 0
        async with self._db.unit() as repo:
            pending = await repo.promises.closed_without_event(MEMORY_SYNCED, limit=MEMORY_BATCH)
        for record in pending:
            try:
                async with self._db.unit() as repo:
                    user = await repo.users.get(record.user_id)
                    if user is None:
                        continue
                    profile_id = user.memory_profile_id
                    if profile_id is None:
                        profile_id = await self._memory.create_profile(
                            await repo.users.phone(user.id)
                        )
                        await repo.users.set_memory_profile(user.id, profile_id)
                    await self._memory.save_promise(
                        profile_id=profile_id,
                        promise_id=record.promise.id,
                        sentence=memory_sentence(record.promise),
                        at=record.updated_at,
                    )
                    await repo.promises.add_event(record.promise.id, MEMORY_SYNCED, {})
                saved += 1
            except MemoryRateLimited:
                log_event("memory_rate_limited")
                break  # back off until the next pass
            except MemoryStoreError as error:
                log_event("memory_failed", error=str(error))
        return saved

    async def forget_user(self, user_id: str) -> None:
        """ "Delete my data": rows, Memory observations and pending jobs."""
        async with self._db.unit() as repo:
            user = await repo.users.get(user_id)
            promise_ids = await repo.promises.ids_for_user(user_id)
            await repo.jobs.cancel_scheduled(promise_ids)
        if self._memory is not None and user is not None and user.memory_profile_id:
            for promise_id in promise_ids:
                await self._memory.delete_promise(
                    profile_id=user.memory_profile_id, promise_id=promise_id
                )
        async with self._db.unit() as repo:
            await repo.users.delete(user_id)
        log_event("user_deleted", count=len(promise_ids))
