"""Risk Agent — W12.2.

Calculates position-sizing metrics from price history:
  - Historical 95% VaR (1-day, % of position)
  - Kelly fraction (half-Kelly, capped at 25%)
  - ATR-based stop-loss and 2:1 take-profit

All math is pure numpy/scipy — no LLM call needed.
"""

import numpy as np
import pandas as pd


def _atr(df: pd.DataFrame, period: int = 14) -> float:
    """Average True Range over the last `period` bars."""
    high = df["high"].values
    low  = df["low"].values
    prev_close = df["close"].shift(1).values

    tr = np.maximum(
        high - low,
        np.maximum(
            np.abs(high - prev_close),
            np.abs(low  - prev_close),
        ),
    )
    # Use the last `period` valid bars (skip first NaN from shift).
    valid = tr[~np.isnan(tr)]
    if len(valid) < period:
        return float(np.nanmean(tr))
    return float(np.mean(valid[-period:]))


def calculate_risk_metrics(
    df: pd.DataFrame,
    signal_direction: str = "BUY",
) -> dict:
    """
    Args:
        df: OHLCV DataFrame with columns close, high, low (DatetimeIndex).
        signal_direction: one of STRONG_BUY, BUY, HOLD, SELL, STRONG_SELL.

    Returns dict with keys matching SignalOutput risk fields:
        kelly_fraction, suggested_position_size, var_95_1d,
        stop_loss_pct, take_profit_pct, volatility_annual.
    """
    close = df["close"].dropna()
    if len(close) < 30:
        # Insufficient data — return conservative defaults.
        return {
            "volatility_annual": 0.30,
            "var_95_1d": 2.0,
            "kelly_fraction": 0.02,
            "suggested_position_size": 0.01,
            "stop_loss_pct": 5.0,
            "take_profit_pct": 10.0,
        }

    returns = close.pct_change().dropna()

    # 1. Annualised volatility
    vol_annual = float(returns.std() * np.sqrt(252))

    # 2. Historical 95% VaR (positive number, % of position)
    var_95 = float(abs(np.percentile(returns, 5)) * 100)

    # 3. Kelly criterion (half-Kelly, capped at 25%)
    wins   = returns[returns > 0]
    losses = returns[returns < 0]
    if len(wins) == 0 or len(losses) == 0:
        kelly = 0.02
    else:
        win_rate  = len(wins) / len(returns)
        avg_win   = float(wins.mean())
        avg_loss  = float(abs(losses.mean()))
        if avg_win == 0:
            kelly = 0.02
        else:
            kelly_full = (win_rate * avg_win - (1 - win_rate) * avg_loss) / avg_win
            kelly = max(0.0, min(kelly_full / 2, 0.25))  # half-Kelly, cap 25%

    # 4. ATR-based stop-loss (2 × ATR as % of last close)
    last_close = float(close.iloc[-1])
    atr_val = _atr(df.dropna(subset=["high", "low", "close"]))
    stop_loss_pct  = (2 * atr_val / last_close) * 100
    take_profit_pct = stop_loss_pct * 2  # 2:1 reward-to-risk

    # 5. Reduce position size if VaR > 5% or vol > 50%
    position_size = kelly
    if var_95 > 5.0:
        position_size *= 0.8
    if vol_annual > 0.5:
        position_size = min(position_size, 0.02)

    # For SELL/STRONG_SELL the position is a short — same sizing logic.
    return {
        "volatility_annual":    round(vol_annual,    4),
        "var_95_1d":            round(var_95,         4),
        "kelly_fraction":       round(kelly,           4),
        "suggested_position_size": round(position_size, 4),
        "stop_loss_pct":        round(stop_loss_pct,  4),
        "take_profit_pct":      round(take_profit_pct, 4),
    }
