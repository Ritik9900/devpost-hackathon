"""JSON event logs that cannot carry call content.

Only field names in ALLOWED_FIELDS are written, and string values are length-capped. Never add a
field that could hold phone numbers, transcript text, names, reference numbers or tokens
(engineering rule 7).
"""

import json
import logging
import sys
import time
from typing import Any

ALLOWED_FIELDS = frozenset(
    {
        "session_id",
        "call_sid",
        "state",
        "event",
        "latency_ms",
        # Measurements and outcomes. None of these hold call content.
        "kind",
        "outcome",
        "refusal",
        "seq",
        "promise_count",
        "change_count",
        "job_id",
        "attempt",
        "status",
        "error",
        "count",
        "answered_by",
        "urgent",
        "last",
        "word_count",
        "wake",
        "command",
        "digit",
        "info_name",
        "keys",
        "valid",
        "direction",
        "connection_type",
        "reconnect_attempt",
        "echo_suspected",
        "duration_ms",
        "reason",
        "speech_setup",
        "path",
        "description",
    }
)
_MAX_STR = 200

logger = logging.getLogger("app.events")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {"ts": round(record.created, 3), "level": record.levelname}
        payload.update(getattr(record, "fields", {}))
        return json.dumps(payload, separators=(",", ":"))


def configure_logging(level: int = logging.INFO) -> None:
    if any(isinstance(h.formatter, _JsonFormatter) for h in logger.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return value[:_MAX_STR]
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value][:20]
    if value is None or isinstance(value, bool | int | float):
        return value
    return type(value).__name__


def log_event(event: str, /, *, level: int = logging.INFO, **fields: Any) -> None:
    unknown = set(fields) - ALLOWED_FIELDS
    if unknown:
        raise ValueError(f"log field not allowed: {sorted(unknown)}")
    clean = {k: _clean(v) for k, v in fields.items()}
    clean["event"] = event
    logger.log(level, event, extra={"fields": clean})


def now_ms() -> float:
    return time.perf_counter() * 1000
