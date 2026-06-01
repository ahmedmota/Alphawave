"""
Momentum backtesting engine using VectorBT 1.0.0.

Strategy: long when N-month rolling return > entry_threshold;
exit after M calendar-trading days. Long-only, no shorts.

VectorBT 1.0.0 note: the `nst` signal helper was removed.
Exits are generated via a vectorized numpy shift on entry positions.
"""

import math
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import vectorbt as vbt

from src.models.backtest_schemas import BacktestResult, EquityPoint

_TRADING_DAYS_PER_MONTH = 21
_MIN_REQUIRED_DAYS = 252  # ~1 year minimum for meaningful stats


def _safe_float(value: float, fallback: float = 0.0) -> float:
    """Return fallback if value is NaN or Inf (e.g. Sharpe with zero variance)."""
    if math.isnan(value) or math.isinf(value):
        return fallback
    return value


def _generate_fixed_holding_exits(
    entries: pd.Series, holding_days: int
) -> pd.Series:
    """For each entry, mark an exit exactly holding_days later (vectorized)."""
    entry_positions = np.where(entries.values)[0]
    exit_positions = np.minimum(entry_positions + holding_days, len(entries) - 1)
    exits_arr = np.zeros(len(entries), dtype=bool)
    exits_arr[exit_positions] = True
    return pd.Series(exits_arr, index=entries.index)


def run_momentum_backtest(
    price_data: pd.DataFrame,
    lookback_months: int = 12,
    holding_days: int = 20,
    entry_threshold: float = 0.0,
    initial_capital: float = 100_000.0,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> BacktestResult:
    """
    Run a time-series momentum strategy on OHLCV data.

    price_data must contain a 'close' column with a DatetimeIndex or date index.
    Returns BacktestResult with all metrics and the full equity curve.
    Raises ValueError when there is insufficient data.
    """
    close = price_data["close"].dropna()

    # Slice to requested date range
    if start_date:
        close = close[close.index >= pd.Timestamp(start_date)]
    if end_date:
        close = close[close.index <= pd.Timestamp(end_date)]

    if len(close) < _MIN_REQUIRED_DAYS:
        raise ValueError(
            f"INSUFFICIENT_DATA: need ≥{_MIN_REQUIRED_DAYS} trading days, "
            f"got {len(close)}"
        )

    actual_start = str(close.index[0].date())
    actual_end = str(close.index[-1].date())

    lookback_trading_days = lookback_months * _TRADING_DAYS_PER_MONTH

    # Momentum signal: rolling return over lookback period
    momentum = close.pct_change(lookback_trading_days)
    entries = momentum > entry_threshold
    # No entries possible until we have enough lookback history
    entries.iloc[:lookback_trading_days] = False

    exits = _generate_fixed_holding_exits(entries, holding_days)

    warning: Optional[str] = None
    num_entries = int(entries.sum())

    if num_entries == 0:
        warning = "No trades generated with these parameters — try a lower entry_threshold"

    # Buy-and-hold benchmark
    benchmark_return = float((close.iloc[-1] / close.iloc[0] - 1) * 100)

    if num_entries == 0:
        # Return a valid zero-trade result
        benchmark_values = (close / close.iloc[0]) * initial_capital
        equity_curve = [
            EquityPoint(date=str(d.date()), value=initial_capital, benchmark=float(b))
            for d, b in zip(close.index, benchmark_values)
        ]
        return BacktestResult(
            ticker=str(price_data.get("ticker", ["UNKNOWN"])[0])
            if "ticker" in price_data.columns else "UNKNOWN",
            strategy_type="momentum",
            params={
                "lookback_months": lookback_months,
                "holding_days": holding_days,
                "entry_threshold": entry_threshold,
                "initial_capital": initial_capital,
            },
            total_return=0.0,
            annualized_return=0.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            max_drawdown=0.0,
            win_rate=0.0,
            profit_factor=0.0,
            num_trades=0,
            avg_trade_return=0.0,
            benchmark_return=benchmark_return,
            outperformance=-benchmark_return,
            equity_curve=equity_curve,
            start_date=actual_start,
            end_date=actual_end,
            warning=warning,
        )

    pf = vbt.Portfolio.from_signals(
        close=close,
        entries=entries,
        exits=exits,
        init_cash=initial_capital,
        fees=0.001,     # 10 bps commission
        slippage=0.001, # 10 bps slippage
        freq="1d",
    )

    total_return = _safe_float(float(pf.total_return() * 100))
    annualized_return = _safe_float(float(pf.annualized_return() * 100))
    sharpe = _safe_float(float(pf.sharpe_ratio()))
    sortino = _safe_float(float(pf.sortino_ratio()))
    max_dd = _safe_float(float(pf.max_drawdown() * 100))

    trades = pf.trades
    win_rate = _safe_float(float(trades.win_rate())) if len(trades.records) > 0 else 0.0
    profit_factor_val = _safe_float(float(trades.profit_factor()), fallback=999.0) if len(trades.records) > 0 else 0.0
    num_trades = len(trades.records)
    avg_trade_ret = _safe_float(float(trades.returns.mean() * 100)) if num_trades > 0 else 0.0

    outperformance = total_return - benchmark_return

    portfolio_value = pf.value()
    benchmark_values = (close / close.iloc[0]) * initial_capital
    equity_curve = [
        EquityPoint(date=str(d.date()), value=float(v), benchmark=float(b))
        for d, v, b in zip(portfolio_value.index, portfolio_value.values, benchmark_values)
    ]

    return BacktestResult(
        ticker="",  # caller sets this
        strategy_type="momentum",
        params={
            "lookback_months": lookback_months,
            "holding_days": holding_days,
            "entry_threshold": entry_threshold,
            "initial_capital": initial_capital,
        },
        total_return=total_return,
        annualized_return=annualized_return,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        max_drawdown=max_dd,
        win_rate=win_rate,
        profit_factor=profit_factor_val,
        num_trades=num_trades,
        avg_trade_return=avg_trade_ret,
        benchmark_return=benchmark_return,
        outperformance=outperformance,
        equity_curve=equity_curve,
        start_date=actual_start,
        end_date=actual_end,
        warning=warning,
    )
