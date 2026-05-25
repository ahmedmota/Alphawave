"""
Synthesis Agent — W5.4.

Combines all 5 analyst outputs into GapAnalysisOutput and persists to
the research_reports DuckDB table.

The hero output is gaps_detected: gaps synthesised and deduplicated across
all analysts, each sourced to a specific filing section or data point.
coverage_score = fraction of 5 standard risk categories with evidence found.
directional_view is optional and synthesised from analyst signals.
"""

import json
import os
from typing import Any

import duckdb
from loguru import logger
from pydantic import BaseModel, Field

from src.llm.router import build_router
from src.models.gap_analysis import GapAnalysisOutput

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")

_TOOL_NAME = "report_gap_analysis"
_TOOL_DESCRIPTION = (
    "Synthesise findings from all analyst agents into a structured gap analysis report. "
    "Identify information gaps in SEC filings and cross-reference with technical, "
    "news, and sentiment signals."
)

_SYSTEM_PROMPT = """You are the Chief Investment Research Officer synthesising a multi-analyst research team's findings.

You receive outputs from 5 specialist analysts: Fundamental (SEC filings), Technical (price action),
News (media coverage), Sentiment (social media), and Pattern (chart patterns).

Your job is to produce a GapAnalysisOutput: a structured report that identifies GAPS — information
that is missing, vague, or contradicted in the company's public disclosures — that a sophisticated
investor would want to investigate further.

RULES:
1. gaps_detected: 3-7 gaps. Each gap must have a specific source_ref citing the filing section,
   indicator, or data point it came from (e.g. "10-K Item 7 MD&A", "RSI=74.7 overbought",
   "Reddit sentiment score -0.17"). Do not invent source refs.
2. coverage_score: fraction of these 5 risk categories with evidence found:
   management transactions, debt covenants, going-concern language,
   segment concentration, litigation disclosures.
3. red_flags: 0-5 items. Only include genuinely concerning signals, not routine disclosures.
4. what_to_investigate_next: 2-4 actionable follow-up questions.
5. directional_view: BULLISH / BEARISH / NEUTRAL with conviction 0.0-1.0.
   Base this on the aggregate of all analyst signals, NOT on guesswork.
   If signals conflict with no clear majority, set conviction <= 0.4.
6. Do not hallucinate analyst data. If an analyst output is missing or null, note it as unavailable."""


def _format_analyst_inputs(state: dict[str, Any]) -> str:
    """Format all 5 analyst outputs into a readable prompt section."""
    parts: list[str] = []

    def _fmt(label: str, key: str) -> None:
        data = state.get(key)
        if data and not isinstance(data, dict) or (isinstance(data, dict) and data.get("status") != "not_implemented"):
            parts.append(f"## {label}\n{json.dumps(data, indent=2, default=str)}")
        else:
            parts.append(f"## {label}\n(unavailable)")

    _fmt("Fundamental Analyst", "fundamental_output")
    _fmt("Technical Analyst", "technical_output")
    _fmt("News Analyst", "news_output")
    _fmt("Sentiment Analyst", "sentiment_output")
    _fmt("Pattern Analyst", "pattern_output")

    ticker = state.get("ticker", "UNKNOWN")
    return (
        f"Ticker: {ticker}\n\n"
        "You have received the following analyst reports:\n\n"
        + "\n\n".join(parts)
        + "\n\nSynthesize these into a GapAnalysisOutput."
    )


def _persist_report_sync(ticker: str, report: GapAnalysisOutput) -> int:
    """Insert the report into research_reports and return the new row id."""
    conn = duckdb.connect(_DUCKDB_PATH)
    try:
        row = conn.execute(
            """
            INSERT INTO research_reports
                (ticker, gaps_detected, coverage_score, red_flags,
                 what_to_investigate_next, directional_view)
            VALUES (?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            [
                ticker.upper(),
                json.dumps([g.model_dump() for g in report.gaps_detected]),
                report.coverage_score,
                json.dumps([f.model_dump() for f in report.red_flags]),
                json.dumps(report.what_to_investigate_next),
                json.dumps(report.directional_view.model_dump()) if report.directional_view else None,
            ],
        ).fetchone()
        return row[0] if row else -1
    finally:
        conn.close()


async def run_synthesis(ticker: str) -> GapAnalysisOutput:
    """
    Standalone entry point for the acceptance check.
    Runs the full research pipeline (analysts + synthesis inside the graph)
    and returns the synthesis result from the graph state.
    """
    from src.agents.graph import run_research

    import uuid
    tid = f"{ticker.upper()}-synth-{uuid.uuid4().hex[:8]}"
    state = await run_research(ticker, tid)

    synthesis_data = state.get("synthesis_output")
    if synthesis_data and isinstance(synthesis_data, dict) and synthesis_data.get("status") != "not_implemented":
        return GapAnalysisOutput.model_validate(synthesis_data)

    # Synthesis node failed or not implemented — run directly from raw state
    return await _synthesise_from_state(dict(state), ticker)


async def run_synthesis_agent(state: dict[str, Any]) -> GapAnalysisOutput:
    """Called by the LangGraph synthesize node with the full ResearchState dict."""
    ticker = state.get("ticker", "UNKNOWN")
    return await _synthesise_from_state(state, ticker)


async def _synthesise_from_state(state: dict[str, Any], ticker: str) -> GapAnalysisOutput:
    import asyncio
    from src.agents.reflection import build_reflection_context

    router = build_router()
    prompt = _format_analyst_inputs(state)

    reflection = await build_reflection_context(ticker)
    if reflection:
        prompt += f"\n\n{reflection}"

    data, llm_resp = await router.complete_structured(
        prompt=prompt,
        tool_name=_TOOL_NAME,
        tool_description=_TOOL_DESCRIPTION,
        output_schema=GapAnalysisOutput,
        system=_SYSTEM_PROMPT,
        max_tokens=4096,
    )

    report = GapAnalysisOutput.model_validate(data)

    row_id = await asyncio.to_thread(_persist_report_sync, ticker, report)
    logger.info(
        f"{ticker}: synthesis complete — {len(report.gaps_detected)} gaps, "
        f"coverage={report.coverage_score:.2f}, report_id={row_id} "
        f"({llm_resp.provider}/{llm_resp.model} ${llm_resp.total_cost_usd:.4f})"
    )

    return report
