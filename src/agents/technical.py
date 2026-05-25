"""
Technical Analyst Agent.

Reads OHLCV from DuckDB (auto-ingests if needed), computes indicators
via pandas-ta, and synthesises TechnicalAnalysis using Claude Haiku 4.5.
All numeric fields are pinned from computed values after LLM returns.
"""

import asyncio
import os

import duckdb
import numpy as np
import pandas as pd
from loguru import logger

from src.data.market import fetch_ohlcv
from src.db.writer import execute_write_many
from src.llm.router import build_router
from src.models.agent_schemas import TechnicalAnalysis

_MIN_BARS = 50
_TOOL_NAME = "report_technical_analysis"
_TOOL_DESCRIPTION = (
    "Report the technical analysis for a publicly traded stock based on "
    "pre-computed price indicators. Do not invent numeric values."
)

_SYSTEM_PROMPT = """You are a senior technical analyst.
You receive pre-computed indicator values and synthesise them into a structured analysis.

CRITICAL RULES:
1. trend must be exactly one of: bullish, bearish, sideways — no other values.
2. rsi_14, support_level, resistance_level will be pinned to provided values after your response.
   Include them in your JSON but they need not be exact.
3. macd_signal: concise phrase describing MACD status (e.g. "bullish crossover above zero",
   "bearish divergence", "below signal line").
4. summary: 2-3 sentences citing specific indicator readings. No invented figures."""

_INSERT_OHLCV = """
INSERT INTO ohlcv (ticker, date, open, high, low, close, volume, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (ticker, date) DO NOTHING
"""


def _db_path() -> str:
    return os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")


def _read_ohlcv_sync(ticker: str) -> pd.DataFrame:
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        rows = conn.execute(
            "SELECT date, open, high, low, close, volume FROM ohlcv "
            "WHERE ticker = ? ORDER BY date",
            [ticker],
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])


async def _ensure_ohlcv(ticker: str) -> pd.DataFrame:
    df = await asyncio.to_thread(_read_ohlcv_sync, ticker)
    if len(df) >= _MIN_BARS:
        return df
    logger.info(f"Technical Agent: {ticker} has {len(df)} bars — ingesting")
    rows, _ = await fetch_ohlcv(ticker)
    if rows:
        params = [
            [r.ticker, r.date, r.open, r.high, r.low, r.close, r.volume, r.source]
            for r in rows
        ]
        await execute_write_many(_INSERT_OHLCV, params)
    return await asyncio.to_thread(_read_ohlcv_sync, ticker)


def _find_col(df: pd.DataFrame, prefix: str) -> str | None:
    for col in df.columns:
        if col.startswith(prefix):
            return col
    return None


def _local_extrema(series: np.ndarray, order: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Return (min_indices, max_indices) without scipy dependency."""
    n = len(series)
    min_idx, max_idx = [], []
    for i in range(order, n - order):
        window = series[i - order: i + order + 1]
        if series[i] == window.min():
            min_idx.append(i)
        if series[i] == window.max():
            max_idx.append(i)
    return np.array(min_idx), np.array(max_idx)


def _compute_indicators_sync(df: pd.DataFrame) -> dict:
    import pandas_ta as ta  # noqa: F401 — imported for .ta accessor

    df = df.copy()
    for col in ("open", "high", "low", "close"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df.ta.rsi(length=14, append=True)
    df.ta.macd(fast=12, slow=26, signal=9, append=True)
    df.ta.bbands(length=20, std=2, append=True)
    df.ta.sma(length=50, append=True)
    df.ta.sma(length=200, append=True)
    df.ta.atr(length=14, append=True)

    # Support / resistance via local extrema over last 90 bars
    tail = df.tail(90)
    lows = tail["low"].values.astype(float)
    highs = tail["high"].values.astype(float)
    min_idx, _ = _local_extrema(lows)
    _, max_idx_h = _local_extrema(highs)

    support = float(np.median(lows[min_idx])) if len(min_idx) else float(np.nanmin(lows))
    resistance = float(np.median(highs[max_idx_h])) if len(max_idx_h) else float(np.nanmax(highs))

    latest = df.iloc[-1]

    def _f(key: str, default: float = 0.0) -> float:
        col = _find_col(df, key) or key
        v = latest.get(col)
        if v is None:
            return default
        try:
            fv = float(v)
            return default if np.isnan(fv) else fv
        except (TypeError, ValueError):
            return default

    macd_val = _f("MACD_12_26_9")
    macd_sig = _f("MACDs_12_26_9")
    macd_hist = _f("MACDh_12_26_9")

    if macd_val > macd_sig and macd_hist > 0:
        macd_desc = "bullish crossover"
    elif macd_val < macd_sig and macd_hist < 0:
        macd_desc = "bearish crossover"
    elif macd_val > macd_sig:
        macd_desc = "above signal line"
    else:
        macd_desc = "below signal line"

    return {
        "rsi_14": _f("RSI_14", 50.0),
        "macd_value": macd_val,
        "macd_signal_line": macd_sig,
        "macd_hist": macd_hist,
        "macd_desc": macd_desc,
        "bb_upper": _f("BBU_20", 0.0),
        "bb_lower": _f("BBL_20", 0.0),
        "bb_mid": _f("BBM_20", 0.0),
        "sma_50": _f("SMA_50", 0.0),
        "sma_200": _f("SMA_200", 0.0),
        "atr_14": _f("ATRr_14", 0.0),
        "close": float(latest["close"]),
        "support_level": support,
        "resistance_level": resistance,
        "data_bars": len(df),
    }


async def run_technical_agent(ticker: str) -> TechnicalAnalysis:
    ticker = ticker.upper()
    logger.info(f"Technical Agent: starting for {ticker}")

    df = await _ensure_ohlcv(ticker)
    if df.empty:
        raise ValueError(f"No OHLCV data available for {ticker}")

    ind = await asyncio.to_thread(_compute_indicators_sync, df)

    prompt = f"""Analyse the technical posture of {ticker} using these pre-computed indicators.

Ticker: {ticker}
Close: ${ind['close']:.2f}
RSI-14: {ind['rsi_14']:.1f}
MACD: {ind['macd_value']:.4f} | Signal line: {ind['macd_signal_line']:.4f} | Hist: {ind['macd_hist']:.4f} ({ind['macd_desc']})
Bollinger Bands (20,2): Upper=${ind['bb_upper']:.2f} Mid=${ind['bb_mid']:.2f} Lower=${ind['bb_lower']:.2f}
50-day SMA: ${ind['sma_50']:.2f}
200-day SMA: ${ind['sma_200']:.2f}
ATR-14: {ind['atr_14']:.4f}
Support (local minima median, last 90 bars): ${ind['support_level']:.2f}
Resistance (local maxima median, last 90 bars): ${ind['resistance_level']:.2f}
Data coverage: {ind['data_bars']} daily bars

Guidelines for trend:
- bullish: close > SMA50 > SMA200 and RSI > 50
- bearish: close < SMA50 < SMA200 and RSI < 50
- sideways: mixed signals or SMA50 ≈ SMA200

Produce the JSON schema with trend, rsi_14, support_level, resistance_level, macd_signal, summary."""

    router = build_router()
    raw_dict, _ = await router.complete_structured(
        prompt=prompt,
        tool_name=_TOOL_NAME,
        tool_description=_TOOL_DESCRIPTION,
        output_schema=TechnicalAnalysis,
        system=_SYSTEM_PROMPT,
        model="claude-haiku-4-5-20251001",
        max_tokens=600,
    )

    # Pin computed values — LLM may not produce exact numbers
    raw_dict["ticker"] = ticker
    raw_dict["rsi_14"] = ind["rsi_14"]
    raw_dict["support_level"] = ind["support_level"]
    raw_dict["resistance_level"] = ind["resistance_level"]

    result = TechnicalAnalysis.model_validate(raw_dict)
    logger.info(
        f"Technical Agent {ticker}: trend={result.trend}, rsi={result.rsi_14:.1f}, "
        f"support=${result.support_level:.2f}, resistance=${result.resistance_level:.2f}"
    )
    return result
