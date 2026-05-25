"""
Reflection Agent — W5.5.

Queries DuckDB for prior research reports and signals on the ticker
(up to 3 within 180 days) and builds a reflection_context string for
injection into the Synthesis Agent's prompt.

Read-only at this stage. Post-mortem grading (was the directional view
correct?) is added in Phase 3 (W12) when there is a 30-day track record.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta

import duckdb
from loguru import logger

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")
_LOOKBACK_DAYS = 180
_MAX_PRIOR = 3


def _fetch_prior_reports_sync(ticker: str) -> list[dict]:
    """
    Fetch up to _MAX_PRIOR research_reports rows within the last _LOOKBACK_DAYS,
    joined with any signals that reference them.
    """
    cutoff = datetime.now() - timedelta(days=_LOOKBACK_DAYS)
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
    try:
        rows = conn.execute(
            """
            SELECT
                r.id,
                r.ticker,
                r.coverage_score,
                r.directional_view,
                r.gaps_detected,
                r.red_flags,
                r.created_at,
                s.direction    AS sig_direction,
                s.conviction   AS sig_conviction,
                s.created_at   AS sig_created_at
            FROM research_reports r
            LEFT JOIN signals s ON s.research_report_id = r.id
            WHERE r.ticker = ?
              AND r.created_at >= ?
            ORDER BY r.created_at DESC
            LIMIT ?
            """,
            [ticker.upper(), cutoff, _MAX_PRIOR],
        ).fetchall()
    finally:
        conn.close()

    cols = [
        "id", "ticker", "coverage_score", "directional_view",
        "gaps_detected", "red_flags", "created_at",
        "sig_direction", "sig_conviction", "sig_created_at",
    ]
    return [dict(zip(cols, row)) for row in rows]


def _format_report(rec: dict, idx: int) -> str:
    """Format a single prior report into a readable context block."""
    date_str = rec["created_at"].strftime("%Y-%m-%d") if rec["created_at"] else "unknown date"

    dv = rec.get("directional_view")
    if isinstance(dv, str):
        try:
            dv = json.loads(dv)
        except Exception:
            dv = None

    direction = dv.get("direction", "?") if dv else "no view"
    conviction = f"{dv.get('conviction', 0):.0%}" if dv else ""
    coverage = f"{rec.get('coverage_score', 0):.0%}"

    gaps_raw = rec.get("gaps_detected") or "[]"
    if isinstance(gaps_raw, str):
        try:
            gaps = json.loads(gaps_raw)
        except Exception:
            gaps = []
    else:
        gaps = gaps_raw if isinstance(gaps_raw, list) else []

    gap_summary = "; ".join(
        g.get("category", "?") for g in gaps[:3] if isinstance(g, dict)
    )
    if len(gaps) > 3:
        gap_summary += f" (+{len(gaps) - 3} more)"

    signal_line = ""
    if rec.get("sig_direction"):
        sig_date = rec["sig_created_at"].strftime("%Y-%m-%d") if rec.get("sig_created_at") else date_str
        signal_line = f"\n  Signal ({sig_date}): {rec['sig_direction']} @ {rec.get('sig_conviction', 0):.0%} conviction"

    return (
        f"Prior report {idx} ({date_str}): "
        f"coverage={coverage}, view={direction} {conviction}"
        f"{signal_line}"
        f"\n  Top gaps: {gap_summary or 'none recorded'}"
    )


async def build_reflection_context(ticker: str) -> str:
    """
    Build a reflection context string for the given ticker.
    Returns empty string when no prior history exists (not an error).
    """
    records = await asyncio.to_thread(_fetch_prior_reports_sync, ticker)

    if not records:
        logger.debug(f"Reflection: no prior reports for {ticker} within {_LOOKBACK_DAYS} days")
        return ""

    lines = [f"PRIOR RESEARCH CONTEXT for {ticker.upper()} (last {_LOOKBACK_DAYS} days):"]
    for i, rec in enumerate(records, 1):
        lines.append(_format_report(rec, i))

    context = "\n".join(lines)
    logger.info(f"Reflection: {len(records)} prior report(s) found for {ticker}")
    return context
