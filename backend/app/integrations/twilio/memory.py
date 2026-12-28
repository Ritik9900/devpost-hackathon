"""Twilio Conversation Memory: a minimal copy of finished promises (AGENTS.md 7.6, P1, optional).

Twilio says Memory is not meant for sensitive information about individuals, so observations hold
one short sentence: no reference numbers, names, health or accessibility details, or account data.
Writes are asynchronous on Twilio's side, so Memory is never used for state; Postgres is the source
of truth. All requests run in a worker thread because the SDK blocks.
"""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client
from twilio.rest.memory.v1.observation import ObservationList
from twilio.rest.memory.v1.profile import ProfileList
from twilio.rest.memory.v1.recall import RecallList


class MemoryStoreError(Exception):
    pass


class MemoryRateLimited(MemoryStoreError):
    """Twilio answered 429. The SDK does not expose Retry-After, so the caller backs off."""


def _source(promise_id: str) -> str:
    # Letters, digits, spaces and _ . / - only, up to 100 characters.
    return f"promise.{promise_id}"[:100]


class ConversationMemory:
    def __init__(self, client: Client, *, store_id: str) -> None:
        self._client = client
        self._store = store_id

    async def create_profile(self, phone: str) -> str:
        """[VERIFY] that Contact.phone is an identifier trait in a new store."""

        def create() -> str:
            data = ProfileList.ProfileData({"traits": {"Contact": {"phone": phone}}})
            profile = self._client.memory.v1.profiles(self._store).create(data)
            return str(profile.id)

        return await self._run(create)

    async def save_promise(
        self, *, profile_id: str, promise_id: str, sentence: str, at: datetime
    ) -> None:
        def create() -> None:
            request = ObservationList.CreateObservationsRequest(
                {
                    "observations": [
                        {
                            "content": sentence,
                            "occurredAt": at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "source": _source(promise_id),
                        }
                    ]
                }
            )
            self._client.memory.v1.observations(self._store, profile_id).create(request)

        await self._run(create)

    async def delete_promise(self, *, profile_id: str, promise_id: str) -> None:
        """Creating returns 202 and no id, so find observations by their source to delete them."""

        def delete() -> None:
            observations = self._client.memory.v1.observations(self._store, profile_id)
            for observation in observations.list(source=_source(promise_id)):
                if observation.id:
                    self._client.memory.v1.observations(
                        self._store, profile_id, observation.id
                    ).delete()

        await self._run(delete)

    async def recall_history(self, *, profile_id: str, company: str) -> object:
        """Relevant results, not proven facts: count matching promises in Postgres before use."""

        def recall() -> object:
            request = RecallList.MemoryRetrievalRequest(
                {"query": f"Broken or late promises from {company}", "observationsLimit": 5}
            )
            return self._client.memory.v1.recall(self._store, profile_id).create(request)

        return await self._run(recall)

    async def _run[T](self, work: Callable[[], T]) -> T:
        try:
            return await asyncio.to_thread(work)
        except TwilioRestException as error:
            if error.status == 429:
                raise MemoryRateLimited("429") from error
            raise MemoryStoreError(f"twilio_{error.code or error.status}") from error
