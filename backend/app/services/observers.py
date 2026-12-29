"""Observers that publish what live sessions do, for the dashboard and the browser follow-up."""

from app.services.clock import WallClock
from app.services.events import ADMIN_TOPIC, EventBus, followup_topic
from app.services.live_session import SessionObserver


class AdminObserver(SessionObserver):
    """Metadata only: which session, what kind, which state, and when. Never what was said."""

    def __init__(
        self, bus: EventBus, *, session_id: str, kind: str, test: bool, clock: WallClock
    ) -> None:
        self._bus = bus
        self._session_id = session_id
        self._kind = kind
        self._test = test
        self._clock = clock

    def _publish(self, event: str, **fields: object) -> None:
        self._bus.publish(
            ADMIN_TOPIC,
            {
                "type": event,
                "sessionId": self._session_id,
                "kind": self._kind,
                "test": self._test,
                "at": self._clock().isoformat(),
                **fields,
            },
        )

    def state(self, state: str) -> None:
        self._publish("session", state=state)

    def ended(self, reason: str) -> None:
        self._publish("sessionEnded", reason=reason)


class FollowupObserver(SessionObserver):
    """A browser follow-up: the witness's lines go to the browser being called, and only there."""

    def __init__(self, bus: EventBus, session_id: str) -> None:
        self._bus = bus
        self._topic = followup_topic(session_id)

    def spoke(self, text: str) -> None:
        self._bus.publish(self._topic, {"type": "caption", "who": "witness", "text": text})

    def state(self, state: str) -> None:
        self._bus.publish(self._topic, {"type": "state", "state": state})

    def ended(self, reason: str) -> None:
        self._bus.publish(self._topic, {"type": "ended", "reason": reason})
