from typing import Literal, Optional

from pydantic import BaseModel, Field


class BullCase(BaseModel):
    ticker: str
    thesis: str = Field(description="Core bullish thesis in 1-2 sentences")
    catalysts: list[str] = Field(min_length=1, max_length=5)
    risk_dismissal: str = Field(description="Why the main bear risks are overblown")
    conviction: float = Field(ge=0.0, le=1.0)


class BearCase(BaseModel):
    ticker: str
    thesis: str = Field(description="Core bearish thesis in 1-2 sentences")
    risks: list[str] = Field(min_length=1, max_length=5)
    bull_rebuttal: str = Field(description="Why the bull case is flawed or insufficient")
    conviction: float = Field(ge=0.0, le=1.0)


class DebateResult(BaseModel):
    ticker: str
    bull_summary: str
    bear_summary: str
    consensus_reached: bool
    summary: str = Field(description="Adjudicator's consensus or split verdict")
    conviction: float = Field(ge=0.0, le=1.0, description="Conviction after debate adjudication")


class SignalOutput(BaseModel):
    id: Optional[int] = None
    ticker: str
    direction: Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]
    conviction: float = Field(ge=0.0, le=1.0)
    suggested_position_size: float = Field(ge=0.0, le=0.25, description="Fraction of portfolio")
    stop_loss_pct: float = Field(ge=0.0, description="Stop-loss as % below entry")
    take_profit_pct: float = Field(ge=0.0, description="Take-profit as % above entry")
    var_95_1d: float = Field(ge=0.0, description="95% 1-day VaR as % of position")
    kelly_fraction: float = Field(ge=0.0, le=1.0)
    key_catalysts: list[str]
    risk_flags: list[str]
    debate_transcript: Optional[str] = None
    rationale: str


class PostMortem(BaseModel):
    id: Optional[int] = None
    signal_id: int
    ticker: str
    original_direction: Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]
    original_conviction: float = Field(ge=0.0, le=1.0)
    realized_return_pct: float
    spy_return_pct: float
    alpha_pct: float
    directional_correct: bool
    reflection_narrative: str = Field(max_length=600)
