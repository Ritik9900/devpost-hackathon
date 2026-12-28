"""Consent to callbacks (F9, product rule 8). Consent rows are append only."""

from app.db.database import Database
from app.db.repositories import Repositories
from app.domain.limits import CONSENT_SCRIPT_VERSION, ConsentKind
from app.observability.log import log_event


async def cancel_all_jobs(repo: Repositories, user_id: str) -> int:
    return await repo.jobs.cancel_scheduled(await repo.promises.ids_for_user(user_id))


class ConsentService:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def record(
        self, *, user_id: str, kind: ConsentKind, granted: bool, call_sid: str | None
    ) -> None:
        async with self._db.unit() as repo:
            await repo.consents.record(
                user_id=user_id,
                kind=kind,
                granted=granted,
                script_version=CONSENT_SCRIPT_VERSION,
                call_sid=call_sid,
            )
        log_event("consent", kind=kind.value, valid=granted)

    async def confirm(self, *, user_id: str, call_sid: str | None) -> None:
        """The right person answered a callback and agreed to talk."""
        async with self._db.unit() as repo:
            await repo.consents.record(
                user_id=user_id,
                kind=ConsentKind.CALLBACK_CONFIRMED,
                granted=True,
                script_version=CONSENT_SCRIPT_VERSION,
                call_sid=call_sid,
            )

    async def withdraw(self, *, user_id: str, call_sid: str | None, reason: str) -> None:
        """ "Stop calling me" or a wrong person: no more calls, effective at once."""
        async with self._db.unit() as repo:
            for kind in (ConsentKind.CALLBACK, ConsentKind.PRACTICE_CALLBACK):
                await repo.consents.record(
                    user_id=user_id,
                    kind=kind,
                    granted=False,
                    script_version=f"{CONSENT_SCRIPT_VERSION}:{reason}",
                    call_sid=call_sid,
                )
            cancelled = await cancel_all_jobs(repo, user_id)
        log_event("consent_withdrawn", reason=reason, count=cancelled)
