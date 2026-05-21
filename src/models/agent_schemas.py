from typing import Literal, Optional

from pydantic import BaseModel, Field


class FundamentalAnalysis(BaseModel):
    ticker: str
    confidence: int = Field(ge=1, le=10)
    revenue_trend: str
    margin_trend: str
    debt_level: str
    red_flags: list[str]
    source_filings: list[str]
    summary: str


class TechnicalAnalysis(BaseModel):
    ticker: str
    trend: Literal["bullish", "bearish", "sideways"]
    rsi_14: float = Field(ge=0, le=100)
    support_level: float = Field(gt=0)
    resistance_level: float = Field(gt=0)
    macd_signal: str
    summary: str


class NewsAnalysis(BaseModel):
    ticker: str
    headline_count_7d: int = Field(ge=0)
    dominant_sentiment: Literal["positive", "negative", "mixed"]
    key_topics: list[str]
    summary: str


class SentimentAnalysis(BaseModel):
    ticker: str
    reddit_mentions_7d: int = Field(ge=0)
    reddit_sentiment: float = Field(ge=-1, le=1)
    social_momentum: Literal["accelerating", "decelerating", "stable"]
    confidence: int = Field(ge=1, le=10)
    summary: str


class PatternAnalysis(BaseModel):
    ticker: str
    detected_pattern: Optional[str] = None
    pattern_confidence: float = Field(ge=0, le=1)
    pattern_implication: Literal["bullish", "bearish", "neutral", "unclear"]
    chart_image_url: str
    summary: str
