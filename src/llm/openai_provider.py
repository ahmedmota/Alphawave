import json
from typing import Any

from openai import AsyncOpenAI
from pydantic import BaseModel

from src.llm.base import LLMProvider, LLMResponse


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o"

    def __init__(self, api_key: str) -> None:
        self._client = AsyncOpenAI(api_key=api_key)

    def _resolve_model(self, model: str | None) -> str:
        m = model or self.default_model
        # Remap Claude model names to the OpenAI default when used as fallback
        if m.startswith("claude-"):
            return self.default_model
        return m

    async def complete(
        self,
        prompt: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        m = self._resolve_model(model)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self._client.chat.completions.create(
            model=m,
            max_tokens=max_tokens,
            messages=messages,
        )
        content = response.choices[0].message.content or ""
        usage = response.usage
        return LLMResponse(
            content=content,
            provider=self.name,
            model=m,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
        )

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
        m = self._resolve_model(model)
        schema_str = json.dumps(output_schema.model_json_schema(), indent=2)
        system_with_schema = (
            f"{system}\n\n" if system else ""
        ) + (
            f"Respond with a single JSON object that validates against this schema "
            f"(tool: {tool_name} — {tool_description}):\n{schema_str}"
        )

        messages = [
            {"role": "system", "content": system_with_schema},
            {"role": "user", "content": prompt},
        ]

        response = await self._client.chat.completions.create(
            model=m,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
            messages=messages,
        )
        raw = response.choices[0].message.content or "{}"
        usage = response.usage
        result: dict[str, Any] = json.loads(raw)

        return result, LLMResponse(
            content=raw,
            provider=self.name,
            model=m,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
        )
