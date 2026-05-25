"""
Research endpoint — W5.6.

POST /api/v1/research  →  ResearchReportResponse
Triggers the full 5-agent + Synthesis pipeline and returns GapAnalysisOutput
fields plus reflection context and pattern summary.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from src.api.deps import validate_ticker
from src.api.rate_limit import limiter
from src.models.gap_analysis import DirectionalView, RedFlag, ResearchGap

router = APIRouter()


class ResearchRequest(BaseModel):
    ticker: str


class ResearchReportResponse(BaseModel):
    ticker: str
    timestamp: str
    gaps_detected: list[ResearchGap]
    coverage_score: float
    red_flags: list[RedFlag]
    what_to_investigate_next: list[str]
    directional_view: Optional[DirectionalView] = None
    reflection_context: str = ""
    pattern_detected: Optional[str] = None
    pattern_implication: Optional[str] = None
    pattern_confidence: Optional[float] = None
    agent_errors: list[str] = []


@router.post("/api/v1/research", response_model=ResearchReportResponse)
@limiter.limit("10/minute")
async def run_research_endpoint(request: Request, req: ResearchRequest) -> ResearchReportResponse:
    ticker = validate_ticker(req.ticker)

    from src.agents.graph import run_research
    from src.agents.reflection import build_reflection_context
    import uuid

    tid = f"{ticker}-{uuid.uuid4().hex[:8]}"
    try:
        state = await run_research(ticker, tid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Research pipeline failed — see server logs")

    synthesis = state.get("synthesis_output") or {}
    if not synthesis or synthesis.get("status") == "not_implemented":
        raise HTTPException(status_code=500, detail="Synthesis failed — no output produced")

    pattern = state.get("pattern_output") or {}
    reflection = await build_reflection_context(ticker)

    return ResearchReportResponse(
        ticker=ticker,
        timestamp=datetime.now(timezone.utc).isoformat(),
        gaps_detected=synthesis.get("gaps_detected", []),
        coverage_score=synthesis.get("coverage_score", 0.0),
        red_flags=synthesis.get("red_flags", []),
        what_to_investigate_next=synthesis.get("what_to_investigate_next", []),
        directional_view=synthesis.get("directional_view"),
        reflection_context=reflection,
        pattern_detected=pattern.get("detected_pattern"),
        pattern_implication=pattern.get("pattern_implication"),
        pattern_confidence=pattern.get("pattern_confidence"),
        agent_errors=state.get("errors", []),
    )
