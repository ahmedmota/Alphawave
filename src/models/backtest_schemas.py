from typing import Optional

from pydantic import BaseModel, Field


class BacktestParameters(BaseModel):
    ticker: str = Field(pattern=r"^[A-Z]{1,6}$")
    lookback_months: int = Field(default=12, ge=1, le=24)
    holding_days: int = Field(default=20, ge=5, le=60)
    entry_threshold: float = Field(default=0.0, ge=-0.20, le=0.20)
    initial_capital: float = Field(default=100_000.0, gt=0)
    start_date: Optional[str] = None  # ISO date; if None, use 3 years ending today
    end_date: Optional[str] = None    # ISO date; if None, use today


class EquityPoint(BaseModel):
    date: str
    value: float
    benchmark: float


class BacktestResult(BaseModel):
    id: Optional[int] = None
    ticker: str
    strategy_type: str = "momentum"
    params: dict
    # Performance metrics
    total_return: float       # percent
    annualized_return: float  # percent
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float       # percent, negative
    win_rate: float           # 0.0–1.0
    profit_factor: float
    num_trades: int
    avg_trade_return: float   # percent
    # Benchmark comparison
    benchmark_return: float   # buy-and-hold percent
    outperformance: float     # total_return - benchmark_return
    # Time series
    equity_curve: list[EquityPoint]
    # Period
    start_date: str
    end_date: str
    # Optional warning surfaced to caller
    warning: Optional[str] = None


class GridSearchRequest(BaseModel):
    ticker: str = Field(pattern=r"^[A-Z]{1,6}$")
    lookback_months: list[int] = Field(min_length=2, max_length=8)
    holding_days: list[int] = Field(min_length=2, max_length=8)
    entry_threshold: float = Field(default=0.0, ge=-0.20, le=0.20)


class GridSearchResult(BaseModel):
    ticker: str
    results: list[BacktestResult]
    best_sharpe_params: dict
