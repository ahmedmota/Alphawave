"""Debate Reflection Agent — W11.4.

Adjudicates the Bull/Bear debate: identifies logical gaps, unsupported
assertions, and forces a consensus or articulates the specific conditions
under which each view would be correct.

Distinct from src/agents/reflection.py (which queries historical signals).
This agent operates on in-memory BullCase + BearCase objects.
"""

from loguru import logger

from src.llm.router import build_router
from src.models.signal_schemas import BearCase, BullCase, DebateResult

_TOOL_NAME = "report_debate_result"
_TOOL_DESCRIPTION = (
    "Report the outcome of a Bull/Bear debate: consensus determination, "
    "adjudicated conviction, and summary of the strongest arguments."
)

_SYSTEM_PROMPT = """You are an independent arbitrator reviewing a structured debate
between a Bull and a Bear analyst about a stock.

CRITICAL RULES:
1. Identify logical fallacies, unsupported assertions, or evidence either side ignored.
2. If one side's argument is clearly stronger, set consensus_reached=true and adopt that side's direction in your summary.
3. If genuinely split (comparable strength), set consensus_reached=false and explain the specific conditions under which each view would be correct.
4. conviction: your confidence in the final verdict (0.0-1.0). If split, use the average of both sides weighted by argument quality.
5. bull_summary: 1-2 sentences capturing the strongest bull argument.
6. bear_summary: 1-2 sentences capturing the strongest bear argument.
7. summary: 2-3 sentences on your verdict, naming the decisive factor."""


async def run_debate_reflection(bull: BullCase, bear: BearCase) -> DebateResult:
    ticker = bull.ticker.upper()
    logger.info(f"Debate Reflection: adjudicating {ticker} (bull={bull.conviction:.2f}, bear={bear.conviction:.2f})")

    prompt = f"""Adjudicate this Bull/Bear debate for {ticker}.

BULL CASE (conviction={bull.conviction:.2f}):
Thesis: {bull.thesis}
Catalysts: {'; '.join(bull.catalysts)}
Risk dismissal: {bull.risk_dismissal}

BEAR CASE (conviction={bear.conviction:.2f}):
Thesis: {bear.thesis}
Risks: {'; '.join(bear.risks)}
Bull rebuttal: {bear.bull_rebuttal}

Produce a DebateResult with your verdict."""

    router = build_router()
    raw_dict, _ = await router.complete_structured(
        prompt=prompt,
        tool_name=_TOOL_NAME,
        tool_description=_TOOL_DESCRIPTION,
        output_schema=DebateResult,
        system=_SYSTEM_PROMPT,
        model="claude-sonnet-4-6",
        max_tokens=600,
    )
    raw_dict["ticker"] = ticker
    result = DebateResult.model_validate(raw_dict)
    logger.info(
        f"Debate Reflection {ticker}: consensus={result.consensus_reached}, "
        f"conviction={result.conviction:.2f}"
    )
    return result
