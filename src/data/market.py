import asyncio
import os
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import yfinance as yf
from loguru import logger


class OHLCVRow(NamedTuple):
    ticker: str
    date: str    # YYYY-MM-DD
    open: float
    high: float
    low: float
    close: float
    volume: int
    source: str


def _fetch_alpaca_sync(ticker: str, api_key: str, secret_key: str) -> list[OHLCVRow]:
    from alpaca.data import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame

    client = StockHistoricalDataClient(api_key, secret_key)
    start = datetime.now(tz=timezone.utc) - timedelta(days=730)
    bars = client.get_stock_bars(
        StockBarsRequest(symbol_or_symbols=ticker, timeframe=TimeFrame.Day, start=start)
    )
    df = bars.df
    if df.empty:
        return []

    # bars.df has a MultiIndex (symbol, timestamp) — flatten it
    df = df.reset_index()
    if "symbol" in df.columns:
        df = df[df["symbol"] == ticker]
    date_col = "timestamp" if "timestamp" in df.columns else df.columns[0]

    rows: list[OHLCVRow] = []
    for _, row in df.iterrows():
        ts = row[date_col]
        date_str = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        rows.append(
            OHLCVRow(
                ticker=ticker,
                date=date_str,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=int(row["volume"]),
                source="alpaca",
            )
        )
    return rows


def _fetch_yfinance_sync(ticker: str) -> list[OHLCVRow]:
    hist = yf.Ticker(ticker).history(period="2y", interval="1d")
    if hist.empty:
        raise ValueError(f"yfinance returned no data for {ticker}")

    rows: list[OHLCVRow] = []
    for ts, row in hist.iterrows():
        date_str = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        rows.append(
            OHLCVRow(
                ticker=ticker,
                date=date_str,
                open=float(row["Open"]),
                high=float(row["High"]),
                low=float(row["Low"]),
                close=float(row["Close"]),
                volume=int(row["Volume"]),
                source="yfinance",
            )
        )
    return rows


async def fetch_ohlcv(ticker: str) -> tuple[list[OHLCVRow], str]:
    """
    Fetch 2 years of daily OHLCV bars. Tries Alpaca first; falls back to
    yfinance on missing keys, empty response, or any exception.
    Returns (rows, source_name).
    """
    api_key = os.getenv("ALPACA_API_KEY", "").strip()
    secret_key = os.getenv("ALPACA_SECRET_KEY", "").strip()

    if api_key and secret_key:
        try:
            rows = await asyncio.to_thread(_fetch_alpaca_sync, ticker, api_key, secret_key)
            if rows:
                logger.info(f"{ticker}: {len(rows)} bars from Alpaca")
                return rows, "alpaca"
            logger.warning(f"{ticker}: Alpaca returned empty — falling back to yfinance")
        except Exception as exc:
            logger.warning(f"{ticker}: Alpaca failed ({exc}) — falling back to yfinance")
    else:
        logger.info(f"{ticker}: Alpaca keys not set — using yfinance")

    rows = await asyncio.to_thread(_fetch_yfinance_sync, ticker)
    logger.info(f"{ticker}: {len(rows)} bars from yfinance")
    return rows, "yfinance"
