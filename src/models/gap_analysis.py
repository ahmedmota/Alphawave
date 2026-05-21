import json
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


def _parse_if_string(v: Any) -> Any:
    """Claude sometimes returns a JSON-encoded string instead of the actual list/dict."""
    if isinstance(v, str):
        stripped = v.strip()
        if stripped.startswith(("[", "{")):
            return json.loads(stripped)
    return v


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

    @model_validator(mode="before")
    @classmethod
    def fill_coverage_score(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if "coverage_score" not in data or data["coverage_score"] is None:
            gaps = data.get("gaps_detected") or []
            if isinstance(gaps, list):
                distinct_cats = {
                    g.get("category", "").lower()
                    for g in gaps
                    if isinstance(g, dict)
                }
                data["coverage_score"] = min(len(distinct_cats) / 5.0, 1.0)
            else:
                data["coverage_score"] = 0.0
        return data

    @field_validator("gaps_detected", "red_flags", "what_to_investigate_next", mode="before")
    @classmethod
    def coerce_list_from_string(cls, v: Any) -> Any:
        return _parse_if_string(v)

    @field_validator("directional_view", mode="before")
    @classmethod
    def coerce_dict_from_string(cls, v: Any) -> Any:
        return _parse_if_string(v)
