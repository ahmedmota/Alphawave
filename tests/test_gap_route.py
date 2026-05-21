"""
Unit tests for POST /api/gap

All external I/O (EDGAR download + Anthropic client) is mocked so no API
keys or network access are required.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")

from src.api.main import app  # noqa: E402 — env must be set first

CLIENT = TestClient(app)

_VALID_TOOL_INPUT = {
    "gaps_detected": [
        {
            "category": "Segment concentration",
            "severity": "HIGH",
            "excerpt": "A significant portion of revenue is concentrated in one geography.",
            "source_ref": "10-K FY2023 Item 1A Risk Factors",
            "what_to_check": "Verify geographic revenue breakdown in Note 11.",
        }
    ],
    "coverage_score": 0.2,
}


def _mock_claude_response(tool_input: dict):
    block = MagicMock()
    block.type = "tool_use"
    block.input = tool_input
    resp = MagicMock()
    resp.content = [block]
    return resp


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

def test_gap_returns_valid_output():
    with (
        patch("src.api.routes.gap.download_filing", new=AsyncMock(return_value="filing text")),
        patch("src.api.routes.gap.AsyncAnthropic") as MockClaude,
    ):
        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(
            return_value=_mock_claude_response(_VALID_TOOL_INPUT)
        )
        MockClaude.return_value = mock_client

        resp = CLIENT.post("/api/gap?ticker=aapl")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data["gaps_detected"]) == 1
    assert data["gaps_detected"][0]["severity"] == "HIGH"
    assert 0.0 <= data["coverage_score"] <= 1.0


def test_gap_normalises_ticker_to_uppercase():
    with (
        patch("src.api.routes.gap.download_filing", new=AsyncMock(return_value="text")) as mock_dl,
        patch("src.api.routes.gap.AsyncAnthropic") as MockClaude,
    ):
        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(
            return_value=_mock_claude_response(_VALID_TOOL_INPUT)
        )
        MockClaude.return_value = mock_client

        CLIENT.post("/api/gap?ticker=nvda")

    mock_dl.assert_awaited_once_with("NVDA")


# ---------------------------------------------------------------------------
# Missing API key
# ---------------------------------------------------------------------------

def test_gap_503_when_no_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    resp = CLIENT.post("/api/gap?ticker=AAPL")
    assert resp.status_code == 503
    assert "ANTHROPIC_API_KEY" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# EDGAR failures
# ---------------------------------------------------------------------------

def test_gap_404_when_filing_not_found():
    with patch(
        "src.api.routes.gap.download_filing",
        new=AsyncMock(side_effect=ValueError("No 10-K filings found for XYZ")),
    ):
        resp = CLIENT.post("/api/gap?ticker=XYZ")

    assert resp.status_code == 404
    assert "No 10-K" in resp.json()["detail"]


def test_gap_502_when_edgar_download_fails():
    with patch(
        "src.api.routes.gap.download_filing",
        new=AsyncMock(side_effect=RuntimeError("EDGAR network error")),
    ):
        resp = CLIENT.post("/api/gap?ticker=AAPL")

    assert resp.status_code == 502
    assert "EDGAR download failed" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# Claude failures
# ---------------------------------------------------------------------------

def test_gap_503_on_authentication_error():
    import anthropic

    mock_resp = MagicMock()
    mock_resp.status_code = 401
    exc = anthropic.AuthenticationError(
        message="invalid key", response=mock_resp, body={}
    )
    with (
        patch("src.api.routes.gap.download_filing", new=AsyncMock(return_value="text")),
        patch("src.api.routes.gap.AsyncAnthropic") as MockClaude,
    ):
        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(side_effect=exc)
        MockClaude.return_value = mock_client

        resp = CLIENT.post("/api/gap?ticker=AAPL")

    assert resp.status_code == 503
    assert "Invalid ANTHROPIC_API_KEY" in resp.json()["detail"]


def test_gap_429_on_rate_limit():
    import anthropic

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    exc = anthropic.RateLimitError(
        message="rate limited", response=mock_resp, body={}
    )
    with (
        patch("src.api.routes.gap.download_filing", new=AsyncMock(return_value="text")),
        patch("src.api.routes.gap.AsyncAnthropic") as MockClaude,
    ):
        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(side_effect=exc)
        MockClaude.return_value = mock_client

        resp = CLIENT.post("/api/gap?ticker=AAPL")

    assert resp.status_code == 429


def test_gap_502_when_no_tool_use_block():
    with (
        patch("src.api.routes.gap.download_filing", new=AsyncMock(return_value="text")),
        patch("src.api.routes.gap.AsyncAnthropic") as MockClaude,
    ):
        # Response with a text block instead of tool_use
        text_block = MagicMock()
        text_block.type = "text"
        mock_resp = MagicMock()
        mock_resp.content = [text_block]
        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(return_value=mock_resp)
        MockClaude.return_value = mock_client

        resp = CLIENT.post("/api/gap?ticker=AAPL")

    assert resp.status_code == 502
    assert "structured output" in resp.json()["detail"]
