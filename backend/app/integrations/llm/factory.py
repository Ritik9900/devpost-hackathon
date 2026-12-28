"""Build the configured extractor. Add a provider by adding a branch here."""

from app.config import Settings
from app.integrations.llm.base import Extractor
from app.integrations.llm.schema import system_prompt


def build_extractor(settings: Settings) -> Extractor | None:
    """None when no provider is configured (allowed only in local and test environments)."""
    if settings.llm_provider is None:
        return None
    if settings.llm_model is None or settings.llm_api_key is None:
        raise ValueError("LLM_MODEL and LLM_API_KEY are required")
    if settings.llm_provider == "anthropic":
        from app.integrations.llm.anthropic import AnthropicExtractor

        return AnthropicExtractor(
            api_key=settings.llm_api_key.get_secret_value(),
            model=settings.llm_model,
            system_prompt=system_prompt(),
            effort=settings.llm_effort,
        )
    raise ValueError(f"unknown LLM_PROVIDER: {settings.llm_provider}")
