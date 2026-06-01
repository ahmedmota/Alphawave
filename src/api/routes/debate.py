"""
Bull/Bear Debate endpoint — W11.5.

POST /api/v1/debate  →  DebateResult

Fetches the latest research report for the ticker (within 24h),
builds agent context from its stored fields, runs Bull + Bear in
parallel, then runs the Debate Reflection Agent.

If no recent report exists, triggers a fresh research run first.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone

import duckdb
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from src.api.deps import validate_ticker
from src.api.rate_limit import limiter
from src.models.signal_schemas import DebateResult

router = APIRouter()

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")
_REPORT_MAX_AGE_HOURS = 24


def _fetch_latest_report(ticker: str) -> dict | None:
    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=_REPORT_MAX_AGE_HOURS)
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
    try:
        row = conn.execute(
            """
            SELECT gaps_detected, red_flags, what_to_investigate_next, directional_view
            FROM research_reports
            WHERE ticker = ?
              AND created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            [ticker, cutoff],
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    def _parse(val):
        if isinstance(val, str):
            try:
                return json.loads(val)
            except Exception:
                return []
        return val or []

    gaps, red_flags, wti, dv = row
    return {
        "gaps_detected": _parse(gaps),
        "red_flags": _parse(red_flags),
        "what_to_investigate_next": _parse(wti),
        "directional_view": _parse(dv),
    }


def _build_agent_state(ticker: str, report: dict) -> dict:
    """Convert a stored report into the state dict expected by Bull/Bear agents."""
    dv = report.get("directional_view") or {}
    gaps = report.get("gaps_detected") or []
    red_flags = report.get("red_flags") or []
    wti = report.get("what_to_investigate_next") or []

    # Reconstruct a lightweight analyst-output-style dict from stored synthesis fields.
    # Bull/Bear agents use .get() on each key, so missing sub-fields are fine.
    return {
        "ticker": ticker,
        "fundamental_output": {
            "red_flags": [g.get("description", "") for g in red_flags if isinstance(g, dict)],
            "summary": dv.get("rationale", ""),
        },
        "technical_output": {
            "trend": (
                "bullish" if dv.get("direction") in ("STRONG_BUY", "BUY")
                else "bearish" if dv.get("direction") in ("STRONG_SELL", "SELL")
                else "sideways"
            ),
        },
        "news_output": {
            "dominant_sentiment": (
                "positive" if dv.get("direction") in ("STRONG_BUY", "BUY")
                else "negative" if dv.get("direction") in ("STRONG_SELL", "SELL")
                else "mixed"
            ),
        },
        "sentiment_output": {"social_momentum": "stable"},
        "pattern_output": {"pattern_implication": "neutral"},
        "synthesis_gaps": [g.get("category", "") for g in gaps if isinstance(g, dict)],
        "key_catalysts": wti[:3],
        "reflection_context": "",
    }


class DebateRequest(BaseModel):
    ticker: str


@router.post("/api/v1/debate", response_model=DebateResult)
@limiter.limit("5/minute")
async def run_debate_endpoint(request: Request, req: DebateRequest) -> DebateResult:
    ticker = validate_ticker(req.ticker)

    # Try to use the most recent stored report for speed.
    report = await asyncio.to_thread(_fetch_latest_report, ticker)

    if report is None:
        # No recent report — run fresh research first.
        from src.agents.graph import run_research
        import uuid
        tid = f"{ticker}-debate-{uuid.uuid4().hex[:8]}"
        try:
            state = await run_research(ticker, tid)
        except Exception:
            raise HTTPException(status_code=500, detail="Research pipeline failed — cannot run debate")

        # Build a minimal report dict from the fresh state.
        synthesis = state.get("synthesis_output") or {}
        report = {
            "gaps_detected": synthesis.get("gaps_detected", []),
            "red_flags": synthesis.get("red_flags", []),
            "what_to_investigate_next": synthesis.get("what_to_investigate_next", []),
            "directional_view": synthesis.get("directional_view", {}),
        }

    agent_state = _build_agent_state(ticker, report)

    from src.agents.bull import run_bull_agent
    from src.agents.bear import run_bear_agent
    from src.agents.debate_reflection import run_debate_reflection
    from src.agents.reflection import build_reflection_context

    reflection = await build_reflection_context(ticker)
    agent_state["reflection_context"] = reflection

    bull_result, bear_result = await asyncio.gather(
        run_bull_agent(agent_state),
        run_bear_agent(agent_state),
    )

    debate_result = await run_debate_reflection(bull_result, bear_result)
    return debate_result
