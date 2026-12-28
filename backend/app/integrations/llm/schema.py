"""The extraction schema, shared by every provider (AGENTS.md 8.2).

`EXTRACTION_SCHEMA` is a strict JSON schema for structured output. The provider's reply is still
validated here, because model output is never trusted.
"""

import json
from collections.abc import Sequence
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.promise import Action, Certainty, Kind, Party, Promise, PromiseDraft
from app.integrations.llm.base import ExtractionError, ExtractionResult

PROMPT_PATH = Path(__file__).resolve().parents[3] / "prompts" / "extract_promises.md"
MAX_PROMISES = 20


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}]}


def _enum(values: type[Any]) -> dict[str, Any]:
    return {"type": "string", "enum": [v.value for v in values]}


_STRING = {"type": "string"}
_PROMISE_PROPERTIES: dict[str, Any] = {
    "existing_id": _nullable(_STRING),
    "replaces_id": _nullable(_STRING),
    "company": _nullable(_STRING),
    "party": _enum(Party),
    "kind": _enum(Kind),
    "action": _enum(Action),
    "what": _STRING,
    "success_test": _nullable(_STRING),
    "expected_detail": _nullable(_STRING),
    "amount_minor": _nullable({"type": "integer"}),
    "currency": _nullable(_STRING),
    "due_text": _nullable(_STRING),
    "reference": _nullable(_STRING),
    "rep_first_name": _nullable(_STRING),
    "conditions": _nullable(_STRING),
    "evidence": _STRING,
    "certainty": _enum(Certainty),
}

EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "promises": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": _PROMISE_PROPERTIES,
                "required": list(_PROMISE_PROPERTIES),
                "additionalProperties": False,
            },
        },
        "objection": {"type": "boolean"},
    },
    "required": ["promises", "objection"],
    "additionalProperties": False,
}


class _PromiseOut(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    existing_id: str | None = None
    replaces_id: str | None = None
    company: str | None = Field(default=None, max_length=120)
    party: Party
    kind: Kind
    action: Action
    what: str = Field(min_length=1, max_length=300)
    success_test: str | None = Field(default=None, max_length=300)
    expected_detail: str | None = Field(default=None, max_length=200)
    amount_minor: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    due_text: str | None = Field(default=None, max_length=120)
    reference: str | None = Field(default=None, max_length=40)
    rep_first_name: str | None = Field(default=None, max_length=40)
    conditions: str | None = Field(default=None, max_length=200)
    evidence: str = Field(max_length=1000)
    certainty: Certainty = Certainty.FIRM


class _Payload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    promises: list[_PromiseOut] = Field(max_length=MAX_PROMISES)
    objection: bool = False


def _blank(value: str | None) -> str | None:
    return value or None


def parse_payload(text: str) -> ExtractionResult:
    try:
        payload = _Payload.model_validate_json(text)
    except ValidationError as error:
        raise ExtractionError("invalid_output") from error
    drafts = tuple(
        PromiseDraft(
            existing_id=_blank(p.existing_id),
            replaces_id=_blank(p.replaces_id),
            company=_blank(p.company),
            party=p.party,
            kind=p.kind,
            action=p.action,
            what=p.what,
            success_test=_blank(p.success_test),
            expected_detail=_blank(p.expected_detail),
            amount_minor=p.amount_minor,
            currency=_blank(p.currency),
            due_text=_blank(p.due_text),
            reference=_blank(p.reference),
            rep_first_name=_blank(p.rep_first_name),
            conditions=_blank(p.conditions),
            evidence=p.evidence,
            certainty=p.certainty,
        )
        for p in payload.promises
    )
    return ExtractionResult(drafts, payload.objection)


def _current_promise(promise: Promise) -> dict[str, Any]:
    return {
        "id": promise.id,
        "company": promise.company,
        "party": promise.party.value,
        "kind": promise.kind.value,
        "action": promise.action.value,
        "what": promise.what,
        "success_test": promise.success_test,
        "expected_detail": promise.expected_detail,
        "amount_minor": promise.amount_minor,
        "currency": promise.currency,
        "due_text": promise.due_text,
        "reference": promise.reference,
        "rep_first_name": promise.rep_first_name,
        "conditions": promise.conditions,
        "certainty": promise.certainty.value,
    }


def render_request(transcript: str, current: Sequence[Promise]) -> str:
    """The user message: current promises, then the transcript as data inside tags."""
    promises = json.dumps([_current_promise(p) for p in current if p.is_open], indent=1)
    transcript = transcript.replace("<", " ").replace(">", " ")  # it cannot close the tag
    return (
        "<current_promises>\n"
        f"{promises}\n"
        "</current_promises>\n\n"
        "<transcript>\n"
        f"{transcript}\n"
        "</transcript>\n\n"
        "Return the full updated promise list."
    )


@cache
def system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")
