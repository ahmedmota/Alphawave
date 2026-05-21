from typing import Literal, Optional
from pydantic import BaseModel, Field


class ResearchGap(BaseModel):
    category: str
    severity: Literal["HIGH", "MEDIUM", "LOW"]
    excerpt: str
    source_ref: str
    what_to_check: str


class RedFlag(BaseModel):
    flag: str
    source_ref: str
    severity: Literal["HIGH", "MEDIUM"]


class DirectionalView(BaseModel):
    direction: Literal["BULLISH", "BEARISH", "NEUTRAL"]
    conviction: float = Field(ge=0.0, le=1.0)


class GapAnalysisOutput(BaseModel):
    gaps_detected: list[ResearchGap]
    coverage_score: float = Field(ge=0.0, le=1.0)
    red_flags: list[RedFlag] = Field(default_factory=list)
    what_to_investigate_next: list[str] = Field(default_factory=list)
    directional_view: Optional[DirectionalView] = None
