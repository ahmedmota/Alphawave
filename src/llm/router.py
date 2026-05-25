import os
from typing import Any

import anthropic
import openai
from loguru import logger
from pydantic import BaseModel

from src.llm.base import LLMProvider, LLMResponse
from src.llm.anthropic_provider import AnthropicProvider
from src.llm.openai_provider import OpenAIProvider

# Any of these exceptions trigger fallback to the next provider.
_FALLBACK_ON = (
    anthropic.AuthenticationError,
    anthropic.RateLimitError,
    anthropic.APIConnectionError,
    anthropic.APIStatusError,        # includes 503
    openai.AuthenticationError,
    openai.RateLimitError,
    openai.APIConnectionError,
    openai.APIStatusError,
)


class LLMRouter:
    def __init__(self, providers: list[LLMProvider]) -> None:
        if not providers:
            raise ValueError("LLMRouter requires at least one provider")
        self._providers = providers

    async def complete(
        self,
        prompt: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                result = await provider.complete(prompt, system, model, max_tokens)
                logger.debug(
                    f"{provider.name} complete: {result.input_tokens}in "
                    f"{result.output_tokens}out ${result.total_cost_usd:.6f}"
                )
                return result
            except _FALLBACK_ON as exc:
                logger.warning(f"{provider.name} failed ({type(exc).__name__}: {exc}) — trying next provider")
                last_exc = exc
        raise RuntimeError(f"All LLM providers failed. Last error: {last_exc}")

    async def complete_structured(
        self,
        prompt: str,
        tool_name: str,
        tool_description: str,
        output_schema: type[BaseModel],
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> tuple[dict[str, Any], LLMResponse]:
        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                result, llm_resp = await provider.complete_structured(
                    prompt, tool_name, tool_description, output_schema, system, model, max_tokens
                )
                logger.debug(
                    f"{provider.name} structured: {llm_resp.input_tokens}in "
                    f"{llm_resp.output_tokens}out ${llm_resp.total_cost_usd:.6f}"
                )
                return result, llm_resp
            except _FALLBACK_ON as exc:
                logger.warning(f"{provider.name} failed ({type(exc).__name__}: {exc}) — trying next provider")
                last_exc = exc
        raise RuntimeError(f"All LLM providers failed. Last error: {last_exc}")

    async def complete_with_image(
        self,
        prompt: str,
        image_path: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                result = await provider.complete_with_image(prompt, image_path, system, model, max_tokens)
                logger.debug(
                    f"{provider.name} vision: {result.input_tokens}in "
                    f"{result.output_tokens}out ${result.total_cost_usd:.6f}"
                )
                return result
            except _FALLBACK_ON as exc:
                logger.warning(f"{provider.name} vision failed ({type(exc).__name__}: {exc}) — trying next provider")
                last_exc = exc
        raise RuntimeError(f"All LLM providers failed (vision). Last error: {last_exc}")


def build_router() -> LLMRouter:
    """Build router from environment. Order: Anthropic → OpenAI."""
    providers: list[LLMProvider] = []

    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if anthropic_key:
        providers.append(AnthropicProvider(api_key=anthropic_key))
    if openai_key:
        providers.append(OpenAIProvider(api_key=openai_key))

    if not providers:
        raise RuntimeError(
            "No LLM providers configured. Set ANTHROPIC_API_KEY and/or OPENAI_API_KEY."
        )
    return LLMRouter(providers)
