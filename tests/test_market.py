"""
Unit tests for src/data/market.fetch_ohlcv

All network calls (Alpaca SDK + yfinance) are mocked.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.data.market import OHLCVRow, fetch_ohlcv

_ALPACA_ROWS = [
    OHLCVRow("AAPL", "2024-01-02", 185.0, 186.0, 184.0, 185.5, 1_000_000, "alpaca"),
    OHLCVRow("AAPL", "2024-01-03", 185.5, 187.0, 185.0, 186.0, 900_000, "alpaca"),
]

_YFINANCE_ROWS = [
    OHLCVRow("AAPL", "2024-01-02", 184.0, 185.5, 183.5, 185.0, 950_000, "yfinance"),
]


# ---------------------------------------------------------------------------
# Alpaca happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_ohlcv_uses_alpaca_when_keys_present(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "secret")

    with patch("src.data.market._fetch_alpaca_sync", return_value=_ALPACA_ROWS):
        rows, source = await fetch_ohlcv("AAPL")

    assert source == "alpaca"
    assert len(rows) == 2
    assert rows[0].ticker == "AAPL"
    assert rows[0].source == "alpaca"


@pytest.mark.asyncio
async def test_fetch_ohlcv_returns_correct_ohlcv_fields(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "secret")

    with patch("src.data.market._fetch_alpaca_sync", return_value=_ALPACA_ROWS):
        rows, _ = await fetch_ohlcv("AAPL")

    r = rows[0]
    assert r.open == 185.0
    assert r.high == 186.0
    assert r.low == 184.0
    assert r.close == 185.5
    assert r.volume == 1_000_000
    assert r.date == "2024-01-02"


# ---------------------------------------------------------------------------
# Fallback to yfinance
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_ohlcv_falls_back_when_no_alpaca_keys(monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)

    with patch("src.data.market._fetch_yfinance_sync", return_value=_YFINANCE_ROWS):
        rows, source = await fetch_ohlcv("AAPL")

    assert source == "yfinance"
    assert rows[0].source == "yfinance"


@pytest.mark.asyncio
async def test_fetch_ohlcv_falls_back_when_alpaca_returns_empty(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "secret")

    with (
        patch("src.data.market._fetch_alpaca_sync", return_value=[]),
        patch("src.data.market._fetch_yfinance_sync", return_value=_YFINANCE_ROWS),
    ):
        rows, source = await fetch_ohlcv("AAPL")

    assert source == "yfinance"
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_fetch_ohlcv_falls_back_when_alpaca_raises(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "secret")

    with (
        patch("src.data.market._fetch_alpaca_sync", side_effect=RuntimeError("connection refused")),
        patch("src.data.market._fetch_yfinance_sync", return_value=_YFINANCE_ROWS),
    ):
        rows, source = await fetch_ohlcv("AAPL")

    assert source == "yfinance"


# ---------------------------------------------------------------------------
# yfinance error bubbles up when both sources fail
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fetch_ohlcv_raises_when_yfinance_fails(monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)

    with patch(
        "src.data.market._fetch_yfinance_sync",
        side_effect=ValueError("yfinance returned no data for FAKE"),
    ):
        with pytest.raises(ValueError, match="yfinance returned no data"):
            await fetch_ohlcv("FAKE")
