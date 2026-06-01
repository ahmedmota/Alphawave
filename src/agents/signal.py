"""Signal generation logic — W12.3.

Combines synthesis directional view, debate result, and risk metrics
into a final SignalOutput per PRD §6.3 logic.
"""

from src.models.signal_schemas import DebateResult, SignalOutput

# Research pipeline uses BULLISH/BEARISH/NEUTRAL; SignalOutput uses BUY/SELL/HOLD.
_DIRECTION_MAP = {
    "BULLISH": "BUY",
    "BEARISH": "SELL",
    "NEUTRAL": "HOLD",
    # Pass-through for already-normalised values
    "STRONG_BUY":   "STRONG_BUY",
    "BUY":          "BUY",
    "HOLD":         "HOLD",
    "SELL":         "SELL",
    "STRONG_SELL":  "STRONG_SELL",
}


def generate_signal(
    ticker: str,
    directional_view: dict,
    debate: DebateResult,
    risk: dict,
    key_catalysts: list[str],
    risk_flags: list[str],
) -> SignalOutput:
    """
    directional_view: {'direction': 'BUY', 'conviction': 0.72, 'rationale': '...'}
    debate: DebateResult from the debate pipeline
    risk: dict from calculate_risk_metrics()
    """
    raw_direction = directional_view.get("direction", "HOLD")
    base_direction = _DIRECTION_MAP.get(raw_direction, "HOLD")
    base_conviction = float(directional_view.get("conviction", 0.0))

    # Debate adjustment (PRD §6.3)
    if debate.consensus_reached:
        conviction = min(base_conviction * 1.1, 1.0)
    else:
        conviction = base_conviction * 0.7

    # Risk overrides
    if risk.get("var_95_1d", 0) > 5.0:
        conviction *= 0.8
    if risk.get("kelly_fraction", 0) <= 0:
        return SignalOutput(
            ticker=ticker,
            direction="HOLD",
            conviction=0.0,
            suggested_position_size=0.0,
            stop_loss_pct=risk.get("stop_loss_pct", 5.0),
            take_profit_pct=risk.get("take_profit_pct", 10.0),
            var_95_1d=risk.get("var_95_1d", 0.0),
            kelly_fraction=0.0,
            key_catalysts=key_catalysts[:3],
            risk_flags=risk_flags[:3],
            debate_transcript=debate.summary,
            rationale="Kelly criterion is zero or negative — no statistical edge detected.",
        )

    # Conviction → direction mapping
    direction = base_direction
    if conviction < 0.3:
        direction = "HOLD"
    elif conviction < 0.5 and direction in ("STRONG_BUY", "STRONG_SELL"):
        direction = "BUY" if direction == "STRONG_BUY" else "SELL"

    rationale = directional_view.get("rationale", "")
    risk_note = (
        f"Risk: vol={risk.get('volatility_annual', 0):.1%}, "
        f"VaR(95%)={risk.get('var_95_1d', 0):.2f}%"
    )

    return SignalOutput(
        ticker=ticker,
        direction=direction,
        conviction=round(conviction, 2),
        suggested_position_size=round(risk.get("suggested_position_size", 0.0), 4),
        stop_loss_pct=round(risk.get("stop_loss_pct", 5.0), 2),
        take_profit_pct=round(risk.get("take_profit_pct", 10.0), 2),
        var_95_1d=round(risk.get("var_95_1d", 0.0), 2),
        kelly_fraction=round(risk.get("kelly_fraction", 0.0), 4),
        key_catalysts=key_catalysts[:3],
        risk_flags=risk_flags[:3],
        debate_transcript=debate.summary,
        rationale=f"{rationale}\n\n{risk_note}".strip(),
    )
