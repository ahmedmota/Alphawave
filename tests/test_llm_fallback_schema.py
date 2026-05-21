"""
Acceptance test for W2.4: with Anthropic returning 503, the router
falls back to OpenAI and returns Pydantic-valid JSON for all 5 schemas.

Uses fully mocked providers — no real API keys required.

Run with:  python tests/test_llm_fallback_schema.py
"""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

import anthropic

from src.llm.router import build_router
from src.models.agent_schemas import (
    FundamentalAnalysis,
    NewsAnalysis,
    PatternAnalysis,
    SentimentAnalysis,
    TechnicalAnalysis,
)

# Minimal valid payloads for each schema — what a mocked OpenAI returns.
_MOCK_RESPONSES: dict[str, dict] = {
    "fundamental_analysis": {
        "ticker": "AAPL",
        "confidence": 7,
        "revenue_trend": "growing",
        "margin_trend": "stable",
        "debt_level": "moderate",
        "red_flags": ["China revenue concentration"],
        "source_filings": ["10-K FY2023 Item 1A"],
        "summary": "Solid fundamentals with moderate execution risk.",
    },
    "technical_analysis": {
        "ticker": "AAPL",
        "trend": "bullish",
        "rsi_14": 58.4,
        "support_level": 170.0,
        "resistance_level": 195.0,
        "macd_signal": "bullish crossover",
        "summary": "Uptrend intact above 50-day SMA.",
    },
    "news_analysis": {
        "ticker": "AAPL",
        "headline_count_7d": 42,
        "dominant_sentiment": "positive",
        "key_topics": ["Vision Pro", "India expansion", "AI features"],
        "summary": "Positive media coverage driven by product launches.",
    },
    "sentiment_analysis": {
        "ticker": "AAPL",
        "reddit_mentions_7d": 310,
        "reddit_sentiment": 0.32,
        "social_momentum": "stable",
        "confidence": 6,
        "summary": "Neutral to mildly positive retail sentiment.",
    },
    "pattern_analysis": {
        "ticker": "AAPL",
        "detected_pattern": "ascending triangle",
        "pattern_confidence": 0.72,
        "pattern_implication": "bullish",
        "chart_image_url": "https://example.com/chart.png",
        "summary": "Ascending triangle breakout setup forming.",
    },
}

_SCHEMAS = [
    (FundamentalAnalysis, "fundamental_analysis", "Fundamental financial analysis"),
    (TechnicalAnalysis,   "technical_analysis",   "Technical chart analysis"),
    (NewsAnalysis,        "news_analysis",         "News sentiment analysis"),
    (SentimentAnalysis,   "sentiment_analysis",    "Social media sentiment analysis"),
    (PatternAnalysis,     "pattern_analysis",      "Chart pattern detection"),
]


def _make_503() -> anthropic.APIStatusError:
    mock_resp = MagicMock()
    mock_resp.status_code = 503
    return anthropic.APIStatusError(
        message="Service temporarily unavailable",
        response=mock_resp,
        body={"error": {"message": "Service temporarily unavailable"}},
    )


def _mock_openai_response(tool_name: str):
    """Build a fake OpenAI chat.completions.create response."""
    payload = json.dumps(_MOCK_RESPONSES[tool_name])
    choice = MagicMock()
    choice.message.content = payload
    usage = MagicMock()
    usage.prompt_tokens = 120
    usage.completion_tokens = 80
    resp = MagicMock()
    resp.choices = [choice]
    resp.usage = usage
    return resp


async def run() -> None:
    passed = 0
    failed = 0

    with (
        patch("src.llm.anthropic_provider.AsyncAnthropic") as MockAnthropic,
        patch("src.llm.openai_provider.AsyncOpenAI") as MockOpenAI,
    ):
        # Anthropic always raises 503.
        mock_anthropic = MagicMock()
        mock_anthropic.messages.create = AsyncMock(side_effect=_make_503())
        MockAnthropic.return_value = mock_anthropic

        # OpenAI returns a pre-crafted valid response per tool.
        mock_openai = MagicMock()
        MockOpenAI.return_value = mock_openai

        # build_router needs at least one key present.
        import os
        if not os.getenv("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = "test-anthropic-key"
        if not os.getenv("OPENAI_API_KEY"):
            os.environ["OPENAI_API_KEY"] = "test-openai-key"

        router = build_router()

        for schema_cls, tool_name, tool_desc in _SCHEMAS:
            mock_openai.chat = MagicMock()
            mock_openai.chat.completions = MagicMock()
            mock_openai.chat.completions.create = AsyncMock(
                return_value=_mock_openai_response(tool_name)
            )

            try:
                result_dict, llm_resp = await router.complete_structured(
                    prompt=f"Generate a sample {tool_name} for AAPL.",
                    tool_name=tool_name,
                    tool_description=tool_desc,
                    output_schema=schema_cls,
                )
                parsed = schema_cls.model_validate(result_dict)
                assert llm_resp.provider == "openai", f"Expected openai, got {llm_resp.provider}"
                assert llm_resp.total_cost_usd > 0, "Expected positive cost"
                print(f"  ✓ {schema_cls.__name__} — provider={llm_resp.provider} cost=${llm_resp.total_cost_usd:.6f}")
                passed += 1
            except Exception as exc:
                print(f"  ✗ {schema_cls.__name__} — {exc}")
                failed += 1

    print(f"\nResult: {passed}/5 passed, {failed}/5 failed")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    print("Testing LLM fallback (Anthropic 503 → OpenAI) for all 5 agent schemas...\n")
    asyncio.run(run())
    sys.exit(0)
