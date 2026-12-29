"""In-memory publish and subscribe for live updates to browsers (server-sent events).

Nothing here is stored. Captions of test calls pass through only to that call's owner, and the
admin topic carries metadata only (states, counts, timings), never what anyone said.
"""

import asyncio
import contextlib
from collections import defaultdict
from collections.abc import AsyncGenerator
from typing import Any

ADMIN_TOPIC = "admin"
QUEUE_SIZE = 200

Event = dict[str, Any]


def test_call_topic(test_call_id: str) -> str:
    return f"test:{test_call_id}"


def followup_topic(session_id: str) -> str:
    return f"followup:{session_id}"


class EventBus:
    def __init__(self) -> None:
        self._subscribers: defaultdict[str, set[asyncio.Queue[Event]]] = defaultdict(set)

    def publish(self, topic: str, event: Event) -> None:
        """Never blocks: a slow subscriber loses its oldest events instead."""
        for queue in list(self._subscribers.get(topic, ())):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            queue.put_nowait(event)

    @contextlib.asynccontextmanager
    async def subscribe(self, topic: str) -> AsyncGenerator[asyncio.Queue[Event]]:
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._subscribers[topic].add(queue)
        try:
            yield queue
        finally:
            self._subscribers[topic].discard(queue)
            if not self._subscribers[topic]:
                del self._subscribers[topic]

    def subscriber_count(self, topic: str) -> int:
        return len(self._subscribers.get(topic, ()))
