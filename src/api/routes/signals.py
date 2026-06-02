"""
Signal endpoints — W12.3 / W12.4 / W14.2.

POST /api/v1/signal                     → SignalOutput  (runs debate + risk + generate)
GET  /api/v1/signal/latest              → SignalOutput  (fetch most recent for ticker)
GET  /api/v1/signal/accuracy            → accuracy stats per ticker
GET  /api/v1/accuracy/dashboard         → aggregate accuracy stats across all tickers
"""

import asyncio
import os

import duckdb
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from src.api.deps import validate_ticker
from src.api.rate_limit import limiter
from src.models.signal_schemas import SignalOutput

router = APIRouter()

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")


class SignalRequest(BaseModel):
    ticker: str
    include_debate: bool = True


async def _get_ohlcv(ticker: str):
    """Fetch OHLCV from DuckDB; ingest from Alpaca if missing."""
    import pandas as pd
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
    try:
        rows = conn.execute(
            "SELECT date, open, high, low, close, volume FROM ohlcv "
            "WHERE ticker = ? ORDER BY date",
            [ticker],
        ).fetchall()
    finally:
        conn.close()

    if rows:
        return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])

    # Ingest then retry
    from src.data.market import fetch_ohlcv
    from src.db.writer import execute_write_many
    price_rows, _ = await fetch_ohlcv(ticker)
    if price_rows:
        await execute_write_many(
            "INSERT OR IGNORE INTO ohlcv (ticker, date, open, high, low, close, volume, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [[r.ticker, r.date, r.open, r.high, r.low, r.close, r.volume, r.source]
             for r in price_rows],
        )
    return await asyncio.to_thread(lambda: _get_ohlcv_sync(ticker))


def _get_ohlcv_sync(ticker: str):
    import pandas as pd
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
    return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])


@router.post("/api/v1/signal", response_model=SignalOutput)
@limiter.limit("5/minute")
async def generate_signal_endpoint(
    request: Request, req: SignalRequest
) -> SignalOutput:
    ticker = validate_ticker(req.ticker)

    # 1. Run or fetch the debate result
    from src.api.routes.debate import _fetch_latest_report, _build_agent_state

    report = await asyncio.to_thread(_fetch_latest_report, ticker)
    if report is None:
        from src.agents.graph import run_research
        import uuid
        state = await run_research(ticker, f"{ticker}-sig-{uuid.uuid4().hex[:8]}")
        synthesis = state.get("synthesis_output") or {}
        report = {
            "gaps_detected": synthesis.get("gaps_detected", []),
            "red_flags": synthesis.get("red_flags", []),
            "what_to_investigate_next": synthesis.get("what_to_investigate_next", []),
            "directional_view": synthesis.get("directional_view", {}),
        }

    agent_state = _build_agent_state(ticker, report)

    from src.agents.reflection import build_reflection_context
    agent_state["reflection_context"] = await build_reflection_context(ticker)

    # 2. Debate pipeline
    from src.agents.bull import run_bull_agent
    from src.agents.bear import run_bear_agent
    from src.agents.debate_reflection import run_debate_reflection

    bull, bear = await asyncio.gather(
        run_bull_agent(agent_state),
        run_bear_agent(agent_state),
    )
    debate = await run_debate_reflection(bull, bear)

    # 3. Risk metrics
    df = await asyncio.to_thread(_get_ohlcv_sync, ticker)
    from src.agents.risk import calculate_risk_metrics
    risk = calculate_risk_metrics(df, signal_direction=report.get("directional_view", {}).get("direction", "HOLD"))

    # 4. Generate signal
    dv = report.get("directional_view") or {}
    key_catalysts = agent_state.get("key_catalysts") or []
    risk_flags = [
        g.get("flag", g) if isinstance(g, dict) else str(g)
        for g in (report.get("red_flags") or [])
    ][:3]

    from src.agents.signal import generate_signal
    sig = generate_signal(
        ticker=ticker,
        directional_view=dv,
        debate=debate,
        risk=risk,
        key_catalysts=key_catalysts,
        risk_flags=risk_flags,
    )

    # 5. Persist
    from src.db.signal_repo import save_signal_sync
    sig_id = await asyncio.to_thread(save_signal_sync, sig)
    sig.id = sig_id

    return sig


@router.get("/api/v1/signal/latest", response_model=SignalOutput)
@limiter.limit("30/minute")
async def get_latest_signal(
    request: Request,
    ticker: str = Query(..., description="Ticker symbol"),
) -> SignalOutput:
    ticker = validate_ticker(ticker)
    from src.db.signal_repo import get_latest_signal_sync
    result = await asyncio.to_thread(get_latest_signal_sync, ticker)
    if result is None:
        raise HTTPException(status_code=404, detail=f"No recent signal for {ticker}")
    return result


@router.get("/api/v1/signal/accuracy")
@limiter.limit("60/minute")
async def get_signal_accuracy(
    request: Request,
    ticker: str = Query(..., description="Ticker symbol"),
    days_forward: int = Query(30, ge=1, le=365, description="Grading horizon in days"),
) -> dict:
    ticker = validate_ticker(ticker)
    from src.db.signal_repo import get_signal_accuracy_sync
    return await asyncio.to_thread(get_signal_accuracy_sync, ticker)


@router.get("/api/v1/accuracy/dashboard")
@limiter.limit("30/minute")
async def get_accuracy_dashboard(
    request: Request,
    days: int = Query(90, ge=1, le=365, description="Look-back window in days"),
) -> dict:
    from src.db.signal_repo import get_accuracy_dashboard_sync
    return await asyncio.to_thread(get_accuracy_dashboard_sync, days)
