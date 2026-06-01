"""Nightly post-mortem job — W12.5.

Runs after market close (5:30pm ET, Mon-Fri) to grade any signals
that are exactly 30 trading days old. Uses NYSE calendar from
pandas_market_calendars for holiday-correct day counting.
"""

import asyncio
import datetime
import json
import os

import duckdb
import pandas as pd
import pandas_market_calendars as mcal
from loguru import logger

from src.db.writer import execute_write

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")
_NYSE = mcal.get_calendar("NYSE")


def count_trading_days(start: datetime.date, end: datetime.date) -> int:
    """Count NYSE trading days in [start, end] inclusive."""
    if end < start:
        return 0
    schedule = _NYSE.schedule(
        start_date=start.isoformat(),
        end_date=end.isoformat(),
    )
    return len(schedule)


def _get_close_price_sync(ticker: str, target_date: datetime.date) -> float | None:
    """Return the closing price for ticker on or just before target_date."""
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
    try:
        row = conn.execute(
            "SELECT close FROM ohlcv WHERE ticker = ? AND date <= ? ORDER BY date DESC LIMIT 1",
            [ticker.upper(), target_date.isoformat()],
        ).fetchone()
    finally:
        conn.close()
    return float(row[0]) if row else None


def _signals_needing_grading_sync() -> list[dict]:
    """Find signals that are ~30 trading days old and have no post-mortem yet."""
    today = datetime.date.today()
    # Look back up to 60 calendar days (covers 30 trading days with margin)
    cutoff_far = today - datetime.timedelta(days=60)
    conn = duckdb.connect(_DUCKDB_PATH, read_only=True)
    try:
        rows = conn.execute(
            """
            SELECT s.id, s.ticker, s.direction, s.conviction, s.rationale,
                   s.key_catalysts, s.risk_flags, CAST(s.created_at AS DATE)
            FROM signals s
            LEFT JOIN post_mortems p ON p.signal_id = s.id
            WHERE p.id IS NULL
              AND s.direction != 'HOLD'
              AND s.created_at >= ?
            ORDER BY s.created_at
            LIMIT 100
            """,
            [cutoff_far.isoformat()],
        ).fetchall()
    finally:
        conn.close()

    result = []
    for row in rows:
        sid, ticker, direction, conviction, rationale, key_cats, risk_flags, signal_date = row
        if signal_date is None:
            continue
        trading_days = count_trading_days(signal_date, today)
        if trading_days >= 28:  # allow 28-32 to handle weekends at boundary
            result.append({
                "id": sid,
                "ticker": ticker,
                "direction": direction,
                "conviction": conviction,
                "rationale": rationale,
                "key_catalysts": json.loads(key_cats) if isinstance(key_cats, str) else (key_cats or []),
                "risk_flags": json.loads(risk_flags) if isinstance(risk_flags, str) else (risk_flags or []),
                "signal_date": signal_date,
            })
    return result


async def _generate_reflection_narrative(
    signal: dict,
    realized_return: float,
    spy_return: float,
    directional_correct: bool,
) -> str:
    """Generate a 100-word reflection using LLM (Haiku — cheap, fast)."""
    from src.llm.router import build_router

    catalysts = "; ".join(signal.get("key_catalysts") or [])
    risks = "; ".join(signal.get("risk_flags") or [])
    alpha = realized_return - spy_return

    prompt = f"""You are reviewing a past trading signal to extract lessons learned.

SIGNAL (generated {signal['signal_date']}):
- Ticker: {signal['ticker']}
- Direction: {signal['direction']}  Conviction: {signal['conviction']:.0%}
- Key catalysts cited: {catalysts or 'none'}
- Risk flags cited: {risks or 'none'}

REALIZED OUTCOME (30 trading days later):
- Ticker return: {realized_return:+.2f}%  SPY return: {spy_return:+.2f}%
- Alpha vs benchmark: {alpha:+.2f}%
- Directionally correct: {directional_correct}

Write a 100-word reflection that:
1. States whether the call was correct
2. Identifies which signals were most predictive vs misleading
3. Suggests one calibration adjustment for future similar setups
Be honest, specific, and brief."""

    router = build_router()
    response = await router.complete(
        prompt=prompt,
        model="claude-haiku-4-5-20251001",
        max_tokens=200,
    )
    return response.content[:600]


async def nightly_postmortem_job() -> int:
    """Grade signals ~30 trading days old. Returns number of post-mortems created."""
    logger.info("Post-mortem job: starting")
    today = datetime.date.today()

    signals = await asyncio.to_thread(_signals_needing_grading_sync)
    logger.info(f"Post-mortem job: {len(signals)} signals to grade")

    created = 0
    for signal in signals:
        ticker = signal["ticker"]
        try:
            entry_price = await asyncio.to_thread(
                _get_close_price_sync, ticker, signal["signal_date"]
            )
            current_price = await asyncio.to_thread(
                _get_close_price_sync, ticker, today
            )
            spy_entry = await asyncio.to_thread(
                _get_close_price_sync, "SPY", signal["signal_date"]
            )
            spy_current = await asyncio.to_thread(
                _get_close_price_sync, "SPY", today
            )

            if not all([entry_price, current_price, spy_entry, spy_current]):
                logger.warning(f"Post-mortem: missing price data for {ticker} signal {signal['id']}")
                continue

            realized = (current_price - entry_price) / entry_price * 100
            spy_ret = (spy_current - spy_entry) / spy_entry * 100
            alpha = realized - spy_ret

            direction = signal["direction"]
            if direction in ("STRONG_BUY", "BUY"):
                directional_correct = realized > 0
            elif direction in ("STRONG_SELL", "SELL"):
                directional_correct = realized < 0
            else:
                directional_correct = abs(realized) < 3

            narrative = await _generate_reflection_narrative(
                signal, realized, spy_ret, directional_correct
            )

            await execute_write(
                """
                INSERT INTO post_mortems (
                    signal_id, ticker, prediction_direction, prediction_conviction,
                    actual_return_30d, spy_return_pct, alpha_pct,
                    directional_correct, narrative, graded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                [
                    signal["id"], ticker, direction, signal["conviction"],
                    realized, spy_ret, alpha,
                    directional_correct, narrative,
                ],
            )
            created += 1
            logger.info(
                f"Post-mortem: {ticker} signal {signal['id']} — "
                f"return={realized:+.2f}%, alpha={alpha:+.2f}%, correct={directional_correct}"
            )
        except Exception as exc:
            logger.error(f"Post-mortem: failed for signal {signal['id']}: {exc}")
            continue

    logger.info(f"Post-mortem job: created {created} post-mortems")
    return created
