import base64
from pathlib import Path
from typing import Any

import anthropic
from anthropic import AsyncAnthropic
from pydantic import BaseModel

from src.llm.base import LLMProvider, LLMResponse


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    default_model = "claude-sonnet-4-6"

    def __init__(self, api_key: str) -> None:
        self._client = AsyncAnthropic(api_key=api_key)

    async def complete(
        self,
        prompt: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        m = model or self.default_model
        response = await self._client.messages.create(
            model=m,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        content = response.content[0].text if response.content else ""
        return LLMResponse(
            content=content,
            provider=self.name,
            model=m,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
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
        m = model or self.default_model
        json_schema = output_schema.model_json_schema()
        # Anthropic tool_use requires no $defs — inline any refs.
        _inline_refs(json_schema)

        tool = {
            "name": tool_name,
            "description": tool_description,
            "input_schema": {
                "type": "object",
                "properties": json_schema.get("properties", {}),
                "required": json_schema.get("required", []),
            },
        }

        response = await self._client.messages.create(
            model=m,
            max_tokens=max_tokens,
            system=system,
            tools=[tool],
            tool_choice={"type": "tool", "name": tool_name},
            messages=[{"role": "user", "content": prompt}],
        )

        tool_result = next(
            (block.input for block in response.content if getattr(block, "type", None) == "tool_use"),
            None,
        )
        if tool_result is None:
            raise ValueError(f"Anthropic returned no tool_use block for tool '{tool_name}'")

        return tool_result, LLMResponse(
            content="",
            provider=self.name,
            model=m,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )


    async def complete_with_image(
        self,
        prompt: str,
        image_path: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        m = model or self.default_model
        image_data = base64.b64encode(Path(image_path).read_bytes()).decode()
        suffix = Path(image_path).suffix.lower().lstrip(".")
        media_type = f"image/{suffix}" if suffix in ("png", "jpeg", "jpg", "webp", "gif") else "image/png"

        response = await self._client.messages.create(
            model=m,
            max_tokens=max_tokens,
            system=system,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_data}},
                    {"type": "text", "text": prompt},
                ],
            }],
        )
        content = response.content[0].text if response.content else ""
        return LLMResponse(
            content=content,
            provider=self.name,
            model=m,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )


def _inline_refs(schema: dict) -> None:
    """Replace $ref pointers with inlined definitions (Anthropic doesn't support $defs)."""
    defs = schema.pop("$defs", {})
    if not defs:
        return
    _resolve(schema, defs)


def _resolve(node: Any, defs: dict) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            ref_key = node["$ref"].split("/")[-1]
            return dict(_resolve(defs.get(ref_key, {}), defs))
        return {k: _resolve(v, defs) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve(item, defs) for item in node]
    return node
