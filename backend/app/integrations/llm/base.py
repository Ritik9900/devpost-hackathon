"""The extractor contract. Every LLM provider sits behind this protocol (AGENTS.md 8.2).

The extractor has no tools and can only return the promise schema, so a spoken "ignore your
instructions" can at worst produce a promise that grounding then rejects.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.domain.promise import Promise, PromiseDraft


class ExtractionError(Exception):
    """The provider failed, timed out, refused or returned invalid output.

    The message is a short reason code, never transcript content.
    """


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    drafts: tuple[PromiseDraft, ...]
    objection: bool


class Extractor(Protocol):
    async def extract(self, transcript: str, current: Sequence[Promise]) -> ExtractionResult:
        """Return the full updated promise list for this transcript."""
        ...

    async def aclose(self) -> None: ...
