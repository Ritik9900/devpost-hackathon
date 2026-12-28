"""Typed Conversation Relay WebSocket messages (AGENTS.md 7.4).

Inbound messages are parsed into small dataclasses; anything unexpected becomes `Unknown` rather
than raising, because ten malformed messages in a row would close the connection on Twilio's side
and we must never crash a live call over a message we do not need.
"""

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Setup:
    session_id: str
    call_sid: str
    caller: str
    direction: str
    custom_parameters: dict[str, str]
    connection_type: str | None = None
    reconnect_attempt: int | None = None

    @property
    def is_reconnect(self) -> bool:
        return self.connection_type == "reconnect"


@dataclass(frozen=True, slots=True)
class Prompt:
    text: str
    last: bool
    lang: str | None = None


@dataclass(frozen=True, slots=True)
class Dtmf:
    digit: str


@dataclass(frozen=True, slots=True)
class Interrupt:
    duration_ms: int | None = None


@dataclass(frozen=True, slots=True)
class Info:
    name: str
    keys: tuple[str, ...] = field(default=())


@dataclass(frozen=True, slots=True)
class RelayError:
    description: str


@dataclass(frozen=True, slots=True)
class Unknown:
    keys: tuple[str, ...]


Inbound = Setup | Prompt | Dtmf | Interrupt | Info | RelayError | Unknown


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def parse_inbound(raw: str) -> Inbound:
    try:
        message = json.loads(raw)
    except json.JSONDecodeError:
        return Unknown(keys=())
    if not isinstance(message, dict):
        return Unknown(keys=())
    kind = message.get("type")
    if kind == "setup":
        params = message.get("customParameters") or {}
        return Setup(
            session_id=_str(message.get("sessionId")),
            call_sid=_str(message.get("callSid")),
            caller=_str(message.get("from")),
            direction=_str(message.get("direction")),
            custom_parameters={str(k): _str(v) for k, v in params.items()}
            if isinstance(params, dict)
            else {},
            connection_type=message.get("connectionType"),
            reconnect_attempt=_int(message.get("reconnectAttempt")),
        )
    if kind == "prompt":
        return Prompt(
            text=_str(message.get("voicePrompt")),
            last=bool(message.get("last", True)),
            lang=message.get("lang"),
        )
    if kind == "dtmf":
        return Dtmf(digit=_str(message.get("digit")))
    if kind == "interrupt":
        return Interrupt(duration_ms=_int(message.get("durationUntilInterruptMs")))
    if kind == "info":
        # [VERIFY] milestone 0: the exact shape of speaker and tokens-played events.
        value = message.get("value")
        keys = sorted(message)
        if isinstance(value, dict):
            keys += [f"value.{k}" for k in sorted(value)]
        return Info(name=_str(message.get("name")), keys=tuple(keys))
    if kind == "error":
        return RelayError(description=_str(message.get("description")))
    return Unknown(keys=tuple(sorted(message)))


# ---- outbound ------------------------------------------------------------------------------


def text_message(text: str) -> dict[str, Any]:
    # No `interruptible` here: it would override the session's keypad-only setting.
    return {"type": "text", "token": text, "last": True}


def voice_message(voice: str, language: str = "en-US") -> dict[str, Any]:
    """Applies to the next text sent. Rate limited, so never send in a loop."""
    return {"type": "config", "language": {"code": language, "voice": voice}}


def end_message(reason: str) -> dict[str, Any]:
    """Ends our leg. Closing the WebSocket would trigger a reconnect instead."""
    return {"type": "end", "handoffData": json.dumps({"reason": reason})}
