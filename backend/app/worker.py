"""The follow-up worker: `uv run python -m app.worker`.

Each pass recovers interrupted dials, places due follow-up calls, syncs finished promises to
Conversation Memory (if configured) and, every hour, deletes data past its retention period.
Several workers may run at once: job claiming uses FOR UPDATE SKIP LOCKED.
"""

import argparse
import asyncio
import contextlib
import signal
from datetime import datetime

from app.config import load_settings
from app.integrations.twilio.calls import TwilioCalls, rest_client
from app.integrations.twilio.memory import ConversationMemory
from app.main import build_database, build_followups
from app.observability.log import configure_logging, log_event
from app.services.clock import utc_now
from app.services.housekeeping import Housekeeping

POLL_SECONDS = 5.0
CLEANUP_EVERY_SECONDS = 3600.0


async def run(*, once: bool = False) -> None:
    configure_logging()
    settings = load_settings()
    rest = settings.twilio_rest()
    if rest is None:
        raise SystemExit(
            "TWILIO_ACCOUNT_SID, TWILIO_API_KEY, TWILIO_API_SECRET and TWILIO_PHONE_NUMBER are "
            "required to place follow-up calls"
        )
    client = rest_client(
        account_sid=rest.account_sid, api_key=rest.api_key, api_secret=rest.api_secret
    )
    calls = TwilioCalls(client, host=settings.public_host, from_number=rest.phone_number)
    memory = (
        ConversationMemory(client, store_id=settings.twilio_memory_store_id)
        if settings.twilio_memory_store_id
        else None
    )
    db = build_database(settings)
    followups = build_followups(settings, db)
    housekeeping = Housekeeping(db, memory)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):  # not available on Windows
            loop.add_signal_handler(sig, stop.set)

    log_event("worker_started", kind="memory" if memory else "no_memory")
    last_cleanup: datetime | None = None
    try:
        while not stop.is_set():
            try:
                await followups.run_dialer_once(calls)
                await housekeeping.sync_memory()
                now = utc_now()
                if (
                    last_cleanup is None
                    or (now - last_cleanup).total_seconds() > CLEANUP_EVERY_SECONDS
                ):
                    await housekeeping.cleanup()
                    last_cleanup = now
            except Exception as error:  # keep the worker alive; the next pass retries
                log_event("worker_pass_failed", error=type(error).__name__)
            if once:
                break
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
    finally:
        await db.dispose()
        log_event("worker_stopped")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the follow-up worker.")
    parser.add_argument("--once", action="store_true", help="run one pass and exit")
    args = parser.parse_args()
    asyncio.run(run(once=args.once))


if __name__ == "__main__":
    main()
