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
from typing import Any

from loguru import logger

from src.db.backtest_repo import get_latest_backtest
from src.db.writer import execute_write_returning
from src.llm.router import build_router
from src.models.gap_analysis import GapAnalysisOutput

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
        if data and (not isinstance(data, dict) or data.get("status") != "not_implemented"):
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


async def _persist_report(ticker: str, report: GapAnalysisOutput) -> int:
    """Insert the report into research_reports via the serialised write lock."""
    rows = await execute_write_returning(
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
    )
    return rows[0][0] if rows else -1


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


async def _format_backtest_context(ticker: str) -> str | None:
    """Return PRD §5.4 backtest context block, or None if no recent backtest exists."""
    import asyncio
    bt = await asyncio.to_thread(get_latest_backtest, ticker, 30)
    if bt is None:
        return None
    return (
        f"RECENT BACKTEST CONTEXT (within last 30 days):\n"
        f"A {bt.strategy_type} strategy on {ticker} from {bt.start_date} to {bt.end_date} produced:\n"
        f"- Sharpe: {bt.sharpe_ratio:.2f}\n"
        f"- Max Drawdown: {bt.max_drawdown:.1f}%\n"
        f"- Outperformance vs buy-and-hold: {bt.outperformance:.1f}%\n\n"
        "If the strategy showed strong historical performance, this is empirical support for "
        "similar setups today. If it failed historically, weight that as a contradicting signal."
    )


async def _synthesise_from_state(state: dict[str, Any], ticker: str) -> GapAnalysisOutput:
    from src.agents.reflection import build_reflection_context

    router = build_router()
    prompt = _format_analyst_inputs(state)

    reflection = await build_reflection_context(ticker)
    if reflection:
        prompt += f"\n\n{reflection}"

    backtest_ctx = await _format_backtest_context(ticker)
    if backtest_ctx:
        prompt += f"\n\n{backtest_ctx}"

    data, llm_resp = await router.complete_structured(
        prompt=prompt,
        tool_name=_TOOL_NAME,
        tool_description=_TOOL_DESCRIPTION,
        output_schema=GapAnalysisOutput,
        system=_SYSTEM_PROMPT,
        max_tokens=4096,
    )

    report = GapAnalysisOutput.model_validate(data)

    row_id = await _persist_report(ticker, report)
    logger.info(
        f"{ticker}: synthesis complete — {len(report.gaps_detected)} gaps, "
        f"coverage={report.coverage_score:.2f}, report_id={row_id} "
        f"({llm_resp.provider}/{llm_resp.model} ${llm_resp.total_cost_usd:.4f})"
    )

    return report
