from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

# Cost per token (USD) keyed by model ID.
_COST: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-6":          (3e-6,    15e-6),
    "claude-haiku-4-5-20251001":  (0.25e-6,  1.25e-6),
    "gpt-4o":                     (2.5e-6,  10e-6),
    "gpt-4o-mini":                (0.15e-6,  0.6e-6),
}


def compute_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    in_cost, out_cost = _COST.get(model, (1e-6, 3e-6))
    return round(in_cost * input_tokens + out_cost * output_tokens, 8)


@dataclass
class LLMResponse:
    content: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    total_cost_usd: float = field(init=False)

    def __post_init__(self) -> None:
        self.total_cost_usd = compute_cost(self.model, self.input_tokens, self.output_tokens)


class LLMProvider(ABC):
    name: str
    default_model: str

    @abstractmethod
    async def complete(
        self,
        prompt: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse: ...

    @abstractmethod
    async def complete_structured(
        self,
        prompt: str,
        tool_name: str,
        tool_description: str,
        output_schema: type[BaseModel],
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> tuple[dict[str, Any], LLMResponse]: ...

    @abstractmethod
    async def complete_with_image(
        self,
        prompt: str,
        image_path: str,
        system: str = "",
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse: ...
