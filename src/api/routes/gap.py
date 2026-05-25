import os

import anthropic
from anthropic import AsyncAnthropic
from fastapi import APIRouter, HTTPException, Query, Request
from loguru import logger

from src.api.deps import validate_ticker
from src.api.rate_limit import limiter
from src.data.edgar import download_filing
from src.models.gap_analysis import GapAnalysisOutput

router = APIRouter()

_SYSTEM_PROMPT = """\
You are a forensic financial analyst specializing in finding research gaps in SEC 10-K filings \
that professional investors miss.

Your task: identify specific risks that are disclosed in the filing but critically under-emphasised, \
omitted from headlines, or require external verification.

Focus on these 5 risk categories:
1. Management transactions — insider selling patterns, dilutive compensation, related-party dealings
2. Debt covenants — covenant thresholds, waiver history, upcoming maturities, refinancing risk
3. Going-concern language — audit qualifications, cash burn vs. runway, liquidity warnings
4. Segment concentration — single customer/geography/product revenue dependence
5. Litigation disclosures — material pending litigation, regulatory investigations, contingent liabilities

Rules:
- Every gap MUST include a verbatim excerpt from the filing (exact quote, not a paraphrase)
- Every source_ref MUST cite the specific Item/section (e.g. "10-K FY2023, Item 1A Risk Factors")
- coverage_score = (# of the 5 categories above with ≥1 gap found) / 5
- Do NOT invent facts not present in the filing text
- Severity HIGH = could materially move the stock; MEDIUM = worth tracking; LOW = minor
"""

_GAP_TOOL: dict = {
    "name": "report_gap_analysis",
    "description": "Report all identified research gaps and risks from the SEC filing.",
    "input_schema": {
        "type": "object",
        "properties": {
            "gaps_detected": {
                "type": "array",
                "description": "Research gaps found in the filing.",
                "items": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string"},
                        "severity": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
                        "excerpt": {"type": "string", "description": "Verbatim quote from the filing"},
                        "source_ref": {"type": "string", "description": "e.g. '10-K FY2023, Item 1A Risk Factors'"},
                        "what_to_check": {"type": "string"},
                    },
                    "required": ["category", "severity", "excerpt", "source_ref", "what_to_check"],
                },
            },
            "coverage_score": {
                "type": "number",
                "description": "Fraction of 5 standard risk categories with ≥1 gap found (0.0–1.0).",
                "minimum": 0.0,
                "maximum": 1.0,
            },
            "red_flags": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "flag": {"type": "string"},
                        "source_ref": {"type": "string"},
                        "severity": {"type": "string", "enum": ["HIGH", "MEDIUM"]},
                    },
                    "required": ["flag", "source_ref", "severity"],
                },
            },
            "what_to_investigate_next": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Ordered list of concrete manual investigation steps.",
            },
            "directional_view": {
                "type": "object",
                "description": "Optional directional view. Omit if the evidence is insufficient.",
                "properties": {
                    "direction": {"type": "string", "enum": ["BULLISH", "BEARISH", "NEUTRAL"]},
                    "conviction": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                },
                "required": ["direction", "conviction"],
            },
        },
        "required": ["gaps_detected", "coverage_score"],
    },
}


@router.post("/api/gap", response_model=GapAnalysisOutput)
@limiter.limit("10/minute")
async def analyze_gap(
    request: Request,
    ticker: str = Query(..., description="Stock ticker symbol, e.g. AAPL"),
) -> GapAnalysisOutput:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="LLM service unavailable")

    ticker = validate_ticker(ticker)
    logger.info(f"Gap analysis requested: {ticker}")

    try:
        filing_text = await download_filing(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error(f"EDGAR download failed for {ticker}: {exc}")
        raise HTTPException(status_code=502, detail="Filing download failed — see server logs")

    logger.info(f"{ticker} filing: {len(filing_text):,} chars → calling Claude")

    try:
        client = AsyncAnthropic(api_key=api_key)
        response = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            system=_SYSTEM_PROMPT,
            tools=[_GAP_TOOL],
            tool_choice={"type": "tool", "name": "report_gap_analysis"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Analyse this 10-K filing for {ticker}. "
                        "Identify all research gaps across the 5 risk categories.\n\n"
                        f"<10k_filing>\n{filing_text}\n</10k_filing>"
                    ),
                }
            ],
        )
    except anthropic.AuthenticationError:
        raise HTTPException(status_code=503, detail="LLM service unavailable")
    except anthropic.RateLimitError:
        raise HTTPException(status_code=429, detail="LLM rate limit — try again shortly")
    except Exception as exc:
        logger.error(f"Claude API error for {ticker}: {exc}")
        raise HTTPException(status_code=502, detail="LLM error — see server logs")

    tool_result = next(
        (block.input for block in response.content if getattr(block, "type", None) == "tool_use"),
        None,
    )
    if tool_result is None:
        logger.error(f"Claude returned no tool_use for {ticker}: {response.content}")
        raise HTTPException(status_code=502, detail="LLM did not return structured output")

    try:
        return GapAnalysisOutput.model_validate(tool_result)
    except Exception as exc:
        logger.error(f"Schema validation failed for {ticker}: {exc}\nData: {tool_result}")
        raise HTTPException(status_code=502, detail="LLM output schema mismatch — see server logs")
