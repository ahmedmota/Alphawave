"""
Chart rendering pipeline — W5.1.

render_chart(ticker, lookback_days) → path to a 1200×800 PNG.

Features:
  - Candlestick OHLC + volume subplot
  - 50-day and 200-day SMA overlays
  - Local swing-high / swing-low annotations (support/resistance dots)
  - Linear-regression trend channel on swing highs and swing lows
  - 24-hour disk cache; re-renders only when last close moved >2% vs cached
"""

import asyncio
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from loguru import logger
from plotly.subplots import make_subplots

from src.data.market import fetch_ohlcv
from src.db.writer import execute_write_many

_CHART_DIR = Path(os.getenv("CHART_DIR", "./data/charts"))
_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")
_CACHE_TTL_HOURS = 24
_PRICE_MOVE_THRESHOLD = 0.02   # 2% — re-render if close moved more than this
_EXTREMA_ORDER = 5             # window half-width for swing detection
_INSERT_OHLCV = """
INSERT INTO ohlcv (ticker, date, open, high, low, close, volume, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (ticker, date) DO NOTHING
"""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _read_ohlcv_sync(ticker: str) -> pd.DataFrame:
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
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
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    for col in ("open", "high", "low", "close"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0).astype(int)
    return df.sort_values("date").reset_index(drop=True)


def _local_extrema(series: np.ndarray, order: int = _EXTREMA_ORDER) -> tuple[np.ndarray, np.ndarray]:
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


def _linreg_channel(x: np.ndarray, y: np.ndarray, full_x: np.ndarray) -> np.ndarray:
    """Fit linear regression through (x, y) and project over full_x range."""
    if len(x) < 2:
        return np.full(len(full_x), np.nan)
    coeffs = np.polyfit(x, y, 1)
    return np.polyval(coeffs, full_x)


def _cache_meta_path(ticker: str) -> Path:
    return _CHART_DIR / f"{ticker.upper()}_cache.json"


def _cached_chart_path(ticker: str) -> Path | None:
    """Return the cached PNG path if it is still fresh and price hasn't moved >2%."""
    meta_path = _cache_meta_path(ticker)
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text())
        png_path = Path(meta["path"])
        if not png_path.exists():
            return None
        rendered_at = datetime.fromisoformat(meta["rendered_at"])
        if datetime.now() - rendered_at > timedelta(hours=_CACHE_TTL_HOURS):
            return None
        cached_close = float(meta.get("last_close", 0))
        return png_path if cached_close > 0 else None
    except Exception:
        return None


def _write_cache_meta(ticker: str, png_path: Path, last_close: float) -> None:
    _CHART_DIR.mkdir(parents=True, exist_ok=True)
    _cache_meta_path(ticker).write_text(json.dumps({
        "path": str(png_path),
        "rendered_at": datetime.now().isoformat(),
        "last_close": last_close,
    }))


def _price_moved(ticker: str, current_close: float) -> bool:
    meta_path = _cache_meta_path(ticker)
    if not meta_path.exists():
        return True
    try:
        meta = json.loads(meta_path.read_text())
        cached = float(meta.get("last_close", 0))
        if cached <= 0:
            return True
        return abs(current_close - cached) / cached > _PRICE_MOVE_THRESHOLD
    except Exception:
        return True


# ---------------------------------------------------------------------------
# Core render (synchronous — called via asyncio.to_thread)
# ---------------------------------------------------------------------------

def _render_sync(ticker: str, df: pd.DataFrame) -> Path:
    """Build and export the chart PNG. Returns the path."""
    _CHART_DIR.mkdir(parents=True, exist_ok=True)

    import pandas_ta as ta  # noqa: F401

    df = df.copy()
    df.ta.sma(length=50, append=True)
    df.ta.sma(length=200, append=True)

    # Detect column names (pandas-ta appends parameter suffixes)
    sma50_col = next((c for c in df.columns if c.startswith("SMA_50")), None)
    sma200_col = next((c for c in df.columns if c.startswith("SMA_200")), None)

    dates = df["date"].dt.strftime("%Y-%m-%d").tolist()
    x_idx = np.arange(len(df))

    # Swing highs/lows for annotations and channel
    highs = df["high"].values.astype(float)
    lows = df["low"].values.astype(float)
    min_idx, _ = _local_extrema(lows)
    _, max_idx = _local_extrema(highs)

    # Trend channels via linear regression through swing points
    support_line = _linreg_channel(min_idx, lows[min_idx], x_idx) if len(min_idx) >= 2 else None
    resistance_line = _linreg_channel(max_idx, highs[max_idx], x_idx) if len(max_idx) >= 2 else None

    # ---- Build figure ----
    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        row_heights=[0.75, 0.25],
        vertical_spacing=0.03,
    )

    # Candlesticks
    fig.add_trace(go.Candlestick(
        x=dates,
        open=df["open"], high=df["high"], low=df["low"], close=df["close"],
        name=ticker,
        increasing_line_color="#26a69a",
        decreasing_line_color="#ef5350",
        showlegend=False,
    ), row=1, col=1)

    # SMA 50
    if sma50_col:
        fig.add_trace(go.Scatter(
            x=dates, y=df[sma50_col],
            mode="lines", name="SMA 50",
            line=dict(color="#f0a500", width=1.5),
        ), row=1, col=1)

    # SMA 200
    if sma200_col:
        fig.add_trace(go.Scatter(
            x=dates, y=df[sma200_col],
            mode="lines", name="SMA 200",
            line=dict(color="#7e57c2", width=1.5),
        ), row=1, col=1)

    # Support channel line
    if support_line is not None:
        fig.add_trace(go.Scatter(
            x=dates, y=support_line.tolist(),
            mode="lines", name="Support trend",
            line=dict(color="#26a69a", width=1, dash="dot"),
            showlegend=True,
        ), row=1, col=1)

    # Resistance channel line
    if resistance_line is not None:
        fig.add_trace(go.Scatter(
            x=dates, y=resistance_line.tolist(),
            mode="lines", name="Resistance trend",
            line=dict(color="#ef5350", width=1, dash="dot"),
            showlegend=True,
        ), row=1, col=1)

    # Swing low dots
    if len(min_idx):
        fig.add_trace(go.Scatter(
            x=[dates[i] for i in min_idx],
            y=lows[min_idx].tolist(),
            mode="markers",
            name="Support",
            marker=dict(color="#26a69a", size=6, symbol="triangle-up"),
            showlegend=True,
        ), row=1, col=1)

    # Swing high dots
    if len(max_idx):
        fig.add_trace(go.Scatter(
            x=[dates[i] for i in max_idx],
            y=highs[max_idx].tolist(),
            mode="markers",
            name="Resistance",
            marker=dict(color="#ef5350", size=6, symbol="triangle-down"),
            showlegend=True,
        ), row=1, col=1)

    # Volume bars
    vol_colors = [
        "#26a69a" if c >= o else "#ef5350"
        for c, o in zip(df["close"], df["open"])
    ]
    fig.add_trace(go.Bar(
        x=dates, y=df["volume"],
        name="Volume",
        marker_color=vol_colors,
        showlegend=False,
    ), row=2, col=1)

    # Layout
    fig.update_layout(
        title=dict(text=f"{ticker} — {len(df)}-day price chart", font=dict(size=16)),
        paper_bgcolor="#1a1a2e",
        plot_bgcolor="#16213e",
        font=dict(color="#e0e0e0", size=11),
        xaxis_rangeslider_visible=False,
        legend=dict(
            orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1,
            font=dict(size=10),
        ),
        width=1200,
        height=800,
        margin=dict(l=60, r=40, t=60, b=40),
    )
    fig.update_yaxes(gridcolor="#2a2a4a", row=1, col=1)
    fig.update_yaxes(gridcolor="#2a2a4a", row=2, col=1)
    fig.update_xaxes(gridcolor="#2a2a4a")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = _CHART_DIR / f"{ticker.upper()}_{ts}.png"
    fig.write_image(str(out_path), format="png", width=1200, height=800, scale=1)
    logger.info(f"chart: rendered {out_path} ({out_path.stat().st_size // 1024}KB)")
    return out_path


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def _ensure_ohlcv(ticker: str) -> None:
    """Ingest OHLCV if the ticker has no rows in DuckDB."""
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM ohlcv WHERE ticker = ?", [ticker]
        ).fetchone()[0]
    finally:
        conn.close()
    if count == 0:
        rows, _ = await fetch_ohlcv(ticker)
        params = [(r.ticker, r.date, r.open, r.high, r.low, r.close, r.volume, r.source) for r in rows]
        await execute_write_many(_INSERT_OHLCV, params)
        logger.info(f"{ticker}: auto-ingested {len(params)} rows for chart rendering")


def render_chart(ticker: str, lookback_days: int = 90) -> str:
    """
    Synchronous entry point used by Pattern Agent and acceptance checks.
    Returns the path to the rendered PNG (str).

    Cache behaviour:
      - Returns existing PNG if rendered < 24h ago AND last close hasn't moved >2%.
      - Re-renders otherwise.
    """
    return asyncio.run(_render_chart_async(ticker, lookback_days))


async def render_chart_async(ticker: str, lookback_days: int = 90) -> str:
    """Async version for use inside FastAPI / LangGraph nodes."""
    return await _render_chart_async(ticker, lookback_days)


async def _render_chart_async(ticker: str, lookback_days: int = 90) -> str:
    await _ensure_ohlcv(ticker)

    df = await asyncio.to_thread(_read_ohlcv_sync, ticker)
    if df.empty:
        raise ValueError(f"No OHLCV data available for {ticker}")

    df = df.tail(lookback_days).reset_index(drop=True)
    current_close = float(df["close"].iloc[-1])

    # Cache check
    cached = _cached_chart_path(ticker)
    if cached and not _price_moved(ticker, current_close):
        logger.info(f"chart: cache hit for {ticker} → {cached}")
        return str(cached)

    png_path = await asyncio.to_thread(_render_sync, ticker, df)
    _write_cache_meta(ticker, png_path, current_close)
    return str(png_path)
