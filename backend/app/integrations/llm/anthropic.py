"""Promise extraction with the Anthropic Messages API and structured output.

The model comes from LLM_MODEL; no model ID is hard-coded (AGENTS.md 8.2). Current API versions
reject sampling parameters such as temperature, so none are sent: the strict schema, the grounding
check and template speech keep the output predictable instead.
"""

from collections.abc import Sequence
from typing import Literal

import anthropic
from anthropic.types import OutputConfigParam

from app.domain.promise import Promise
from app.integrations.llm.base import ExtractionError, ExtractionResult
from app.integrations.llm.schema import EXTRACTION_SCHEMA, parse_payload, render_request

TIMEOUT_SECONDS = 4.0
MAX_RETRIES = 1
MAX_TOKENS = 8000


class AnthropicExtractor:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        system_prompt: str,
        effort: Literal["low", "medium", "high"] | None = None,
        timeout: float = TIMEOUT_SECONDS,
        max_retries: int = MAX_RETRIES,
    ) -> None:
        # The SDK retries timeouts and retryable errors itself; max_retries=1 is the one retry.
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key, timeout=timeout, max_retries=max_retries
        )
        self._model = model
        self._system = system_prompt
        self._effort = effort

    async def extract(self, transcript: str, current: Sequence[Promise]) -> ExtractionResult:
        output_config: OutputConfigParam = {
            "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA}
        }
        if self._effort:
            output_config["effort"] = self._effort
        try:
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                system=self._system,
                messages=[{"role": "user", "content": render_request(transcript, current)}],
                output_config=output_config,
            )
        except anthropic.APITimeoutError as error:
            raise ExtractionError("timeout") from error
        except anthropic.RateLimitError as error:
            raise ExtractionError("rate_limited") from error
        except anthropic.APIStatusError as error:
            raise ExtractionError(f"status_{error.status_code}") from error
        except anthropic.APIConnectionError as error:
            raise ExtractionError("connection") from error

        if response.stop_reason != "end_turn":
            raise ExtractionError(f"stop_{response.stop_reason}")
        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise ExtractionError("no_text")
        return parse_payload(text)

    async def aclose(self) -> None:
        await self._client.close()
