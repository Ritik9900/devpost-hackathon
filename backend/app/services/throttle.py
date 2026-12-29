"""A sliding-window rate limit, in memory (the API runs as one instance)."""

import time
from collections import defaultdict, deque
from collections.abc import Callable


class Throttle:
    def __init__(
        self, *, limit: int, per_seconds: float, ticks: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit = limit
        self._window = per_seconds
        self._ticks = ticks
        self._events: defaultdict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        """Count one attempt for `key`. False once the limit for the window is reached."""
        now = self._ticks()
        events = self._events[key]
        while events and events[0] <= now - self._window:
            events.popleft()
        if len(events) >= self._limit:
            return False
        events.append(now)
        if len(self._events) > 10_000:  # forget idle keys so memory stays bounded
            for idle in [k for k, v in self._events.items() if not v]:
                del self._events[idle]
        return True
