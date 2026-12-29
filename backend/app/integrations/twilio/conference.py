"""Twilio conferences: how a test call joins three lines without a phone's merge button.

Each line is a conference participant dialled from one of our numbers to another of our numbers.
The number that answers runs its own TwiML: the witness (Conversation Relay) or a simulated person
(Media Streams to Gemini). That is the fallback design in AGENTS.md section 13. The SDK blocks, so
requests run in a worker thread.
"""

import asyncio

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.integrations.twilio.calls import CallError


class TwilioConferences:
    def __init__(self, client: Client) -> None:
        self._client = client

    async def add(
        self,
        conference: str,
        *,
        from_: str,
        to: str,
        label: str,
        time_limit: int,
        end_conference_on_exit: bool = False,
    ) -> str:
        """Dial `to` into the conference named `conference`. Twilio creates it if needed."""

        def create() -> str:
            participant = self._client.conferences(conference).participants.create(
                from_=from_,
                to=to,
                label=label,
                beep="false",
                start_conference_on_enter=True,
                end_conference_on_exit=end_conference_on_exit,
                early_media=False,
                record=False,
                time_limit=time_limit,
                timeout=30,
            )
            return str(participant.call_sid)

        try:
            return await asyncio.to_thread(create)
        except TwilioRestException as error:
            raise CallError(f"twilio_{error.code or error.status}") from error

    async def end(self, conference: str) -> None:
        """End every live conference with this name. Ending one already over is not an error."""

        def finish() -> None:
            for room in self._client.conferences.list(
                friendly_name=conference, status="in-progress", limit=5
            ):
                room.update(status="completed")

        try:
            await asyncio.to_thread(finish)
        except TwilioRestException as error:
            raise CallError(f"twilio_{error.code or error.status}") from error
