"""Outbound follow-up calls through the Twilio REST API (AGENTS.md 7.5).

The SDK blocks, so every request runs in a worker thread. Creating a call is not idempotent: the
caller must record that it is dialling before calling `place_followup`.
"""

import asyncio
from datetime import datetime

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.integrations.twilio.twiml import code_call_twiml


class CallError(Exception):
    """Twilio refused or failed the request. The message holds only the Twilio error code."""


def rest_client(*, account_sid: str, api_key: str, api_secret: str) -> Client:
    """REST calls use an API key; the Auth Token is only for checking signatures."""
    return Client(api_key, api_secret, account_sid)


class TwilioCalls:
    def __init__(
        self,
        client: Client,
        *,
        host: str,
        from_number: str,
        time_limit_seconds: int = 300,
    ) -> None:
        self._client = client
        self._host = host
        self._from = from_number
        self._time_limit = time_limit_seconds

    async def place_followup(self, *, to: str, job_id: str) -> str:
        """Start the call and return its SID."""
        host = self._host

        # A browser has no voicemail, so answering-machine detection is only for phones.
        detection: dict[str, object] = (
            {}
            if to.startswith("client:")
            else {"machine_detection": "Enable", "machine_detection_timeout": 8}
        )

        def create() -> str:
            call = self._client.calls.create(
                to=to,
                from_=self._from,
                url=f"https://{host}/twilio/voice/followup?job={job_id}",
                method="POST",
                timeout=25,
                time_limit=self._time_limit,
                status_callback=f"https://{host}/twilio/voice/status?job={job_id}",
                status_callback_event=["answered", "completed"],
                status_callback_method="POST",
                **detection,
            )
            return str(call.sid)

        try:
            return await asyncio.to_thread(create)
        except TwilioRestException as error:
            raise CallError(f"twilio_{error.code or error.status}") from error

    async def place_code_call(self, *, to: str, code: str) -> str:
        """F13: read a one-time code to the user, twice, with no other detail."""
        twiml = code_call_twiml(code)

        def create() -> str:
            call = self._client.calls.create(to=to, from_=self._from, twiml=twiml, time_limit=60)
            return str(call.sid)

        try:
            return await asyncio.to_thread(create)
        except TwilioRestException as error:
            raise CallError(f"twilio_{error.code or error.status}") from error

    async def find_call(self, *, to: str, since: datetime) -> str | None:
        """The SID of a call we placed to `to` since `since`, if Twilio has one.

        Used after a crash while dialling, so a job is never redialled blindly.
        """

        def lookup() -> str | None:
            for call in self._client.calls.list(to=to, from_=self._from, limit=20):
                created = call.date_created
                if created is not None and created >= since:
                    return str(call.sid)
            return None

        try:
            return await asyncio.to_thread(lookup)
        except TwilioRestException as error:
            raise CallError(f"twilio_{error.code or error.status}") from error
