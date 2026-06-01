"""
Watchlist API routes — W13.2.

POST   /api/v1/watchlist                    → add ticker to watchlist
GET    /api/v1/watchlist                    → list all watchlist entries
DELETE /api/v1/watchlist/{ticker}           → remove ticker (204)
POST   /api/v1/watchlist/{ticker}/research  → re-run research + signal, update last_research_at
"""

import asyncio

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel

from src.api.deps import validate_ticker
from src.api.rate_limit import limiter
from src.db.watchlist_repo import (
    add_to_watchlist,
    list_watchlist,
    remove_from_watchlist,
    update_last_research,
)

router = APIRouter()


class WatchlistAddRequest(BaseModel):
    ticker: str
    notes: str | None = None


@router.post("/api/v1/watchlist")
@limiter.limit("30/minute")
async def add_watchlist_entry(request: Request, body: WatchlistAddRequest):
    ticker = validate_ticker(body.ticker)
    row = await asyncio.to_thread(add_to_watchlist, ticker, body.notes)
    return row


@router.get("/api/v1/watchlist")
@limiter.limit("60/minute")
async def get_watchlist(request: Request):
    return await asyncio.to_thread(list_watchlist)


@router.delete("/api/v1/watchlist/{ticker}", status_code=204)
@limiter.limit("30/minute")
async def delete_watchlist_entry(request: Request, ticker: str):
    upper = validate_ticker(ticker)
    found = await asyncio.to_thread(remove_from_watchlist, upper)
    if not found:
        raise HTTPException(status_code=404, detail=f"{upper} not in watchlist")


async def _run_research_and_signal(ticker: str) -> None:
    """Background task: research → signal → stamp last_research_at."""
    try:
        from src.agents.graph import run_research
        import uuid

        state = await run_research(ticker, f"{ticker}-wl-{uuid.uuid4().hex[:8]}")

        from src.api.routes.signals import _get_ohlcv_sync
        from src.agents.bull import run_bull_agent
        from src.agents.bear import run_bear_agent
        from src.agents.debate_reflection import run_debate_reflection
        from src.agents.risk import calculate_risk_metrics
        from src.agents.signal import generate_signal
        from src.db.signal_repo import save_signal_sync
        from src.api.routes.debate import _build_agent_state
        from src.agents.reflection import build_reflection_context

        synthesis = state.get("synthesis_output") or {}
        report = {
            "gaps_detected": synthesis.get("gaps_detected", []),
            "red_flags": synthesis.get("red_flags", []),
            "what_to_investigate_next": synthesis.get("what_to_investigate_next", []),
            "directional_view": synthesis.get("directional_view", {}),
        }
        agent_state = _build_agent_state(ticker, report)
        agent_state["reflection_context"] = await build_reflection_context(ticker)

        bull, bear = await asyncio.gather(
            run_bull_agent(agent_state), run_bear_agent(agent_state)
        )
        debate = await run_debate_reflection(bull, bear)

        df = await asyncio.to_thread(_get_ohlcv_sync, ticker)
        risk = calculate_risk_metrics(
            df,
            signal_direction=report.get("directional_view", {}).get("direction", "HOLD"),
        )

        dv = report.get("directional_view") or {}
        risk_flags = [
            g.get("flag", g) if isinstance(g, dict) else str(g)
            for g in (report.get("red_flags") or [])
        ][:3]

        sig = generate_signal(
            ticker=ticker,
            directional_view=dv,
            debate=debate,
            risk=risk,
            key_catalysts=[],
            risk_flags=risk_flags,
        )
        sig_id = await asyncio.to_thread(save_signal_sync, sig)
        sig.id = sig_id
    finally:
        await asyncio.to_thread(update_last_research, ticker)


@router.post("/api/v1/watchlist/{ticker}/research", status_code=202)
@limiter.limit("5/minute")
async def trigger_watchlist_research(
    request: Request, ticker: str, background_tasks: BackgroundTasks
):
    upper = validate_ticker(ticker)
    items = await asyncio.to_thread(list_watchlist)
    if not any(i["ticker"] == upper for i in items):
        raise HTTPException(status_code=404, detail=f"{upper} not in watchlist")
    background_tasks.add_task(_run_research_and_signal, upper)
    return {"ticker": upper, "status": "research_queued"}
