"""
W2.4: with Anthropic returning 503, the router falls back to OpenAI
and returns Pydantic-valid JSON for all 5 agent schemas.

Uses fully mocked providers — no real API keys required.
"""

import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import anthropic
import pytest

from src.llm.router import build_router
from src.models.agent_schemas import (
    FundamentalAnalysis,
    NewsAnalysis,
    PatternAnalysis,
    SentimentAnalysis,
    TechnicalAnalysis,
)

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


@pytest.mark.asyncio
@pytest.mark.parametrize("schema_cls,tool_name,tool_desc", _SCHEMAS)
async def test_llm_fallback_anthropic_503(schema_cls, tool_name, tool_desc):
    """Anthropic 503 → router falls back to OpenAI, returns valid schema."""
    with (
        patch("src.llm.anthropic_provider.AsyncAnthropic") as MockAnthropic,
        patch("src.llm.openai_provider.AsyncOpenAI") as MockOpenAI,
    ):
        mock_anthropic = MagicMock()
        mock_anthropic.messages.create = AsyncMock(side_effect=_make_503())
        MockAnthropic.return_value = mock_anthropic

        mock_openai = MagicMock()
        mock_openai.chat = MagicMock()
        mock_openai.chat.completions = MagicMock()
        mock_openai.chat.completions.create = AsyncMock(
            return_value=_mock_openai_response(tool_name)
        )
        MockOpenAI.return_value = mock_openai

        os.environ.setdefault("ANTHROPIC_API_KEY", "test-anthropic-key")
        os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")

        router = build_router()
        result_dict, llm_resp = await router.complete_structured(
            prompt=f"Generate a sample {tool_name} for AAPL.",
            tool_name=tool_name,
            tool_description=tool_desc,
            output_schema=schema_cls,
        )

        parsed = schema_cls.model_validate(result_dict)
        assert llm_resp.provider == "openai"
        assert llm_resp.total_cost_usd > 0
        assert parsed.ticker == "AAPL"
