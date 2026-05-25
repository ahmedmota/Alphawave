"""
Pattern Agent — W5.2.

Renders a candlestick chart via W5.1 pipeline, submits to vision LLM,
and returns PatternAnalysis. Routes through LLMRouter (Anthropic → OpenAI
fallback), so runs on gpt-4o when Anthropic credits are unavailable.

detected_pattern may be None — that is a valid output when confidence < 0.5.
"""

from src.data.chart import render_chart_async
from src.llm.router import build_router
from src.models.agent_schemas import PatternAnalysis

_SYSTEM_PROMPT = """You are a senior technical analyst specialising in chart pattern recognition.
You will be shown a candlestick chart for a publicly traded stock.

RULES:
1. Identify only well-established patterns: head-and-shoulders, double top/bottom,
   ascending/descending/symmetrical triangle, bull/bear flag, cup-and-handle,
   wedge (rising/falling), channel (uptrend/downtrend).
2. If no clear pattern is visible, set detected_pattern to null and pattern_confidence to 0.0.
3. Confidence below 0.5 MUST result in detected_pattern being null.
4. pattern_implication must be one of: bullish, bearish, neutral, unclear.
5. summary: 2-3 sentences describing what you see, citing visible price structure.
   Do not invent data not visible in the chart."""

_USER_PROMPT = """Analyse the candlestick chart in this image.

Respond with a JSON object with these exact fields:
{
  "detected_pattern": <string or null>,
  "pattern_confidence": <float 0.0-1.0>,
  "pattern_implication": <"bullish"|"bearish"|"neutral"|"unclear">,
  "summary": <string>
}

If confidence < 0.5, set detected_pattern to null."""


async def run_pattern_agent(ticker: str) -> PatternAnalysis:
    chart_path = await render_chart_async(ticker, lookback_days=90)

    router = build_router()
    resp = await router.complete_with_image(
        prompt=_USER_PROMPT,
        image_path=chart_path,
        system=_SYSTEM_PROMPT,
        max_tokens=1024,
    )

    import json, re
    raw = resp.content.strip()

    # Vision LLMs frequently prepend prose before the JSON block. Extract
    # the first {...} span directly rather than relying on fence stripping.
    json_match = re.search(r"\{[\s\S]*\}", raw)
    if json_match:
        raw = json_match.group(0)
    else:
        # Fall back to fence stripping for well-formatted responses
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {}

    return PatternAnalysis(
        ticker=ticker.upper(),
        detected_pattern=data.get("detected_pattern"),
        pattern_confidence=float(data.get("pattern_confidence", 0.0)),
        pattern_implication=data.get("pattern_implication", "unclear"),
        chart_image_url=chart_path,
        summary=data.get("summary", ""),
    )
