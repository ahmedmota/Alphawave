"""Signal DuckDB repository — W12.4 / W14.2."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from src.models.signal_schemas import SignalOutput

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")


def _db_path() -> str:
    path = Path(os.getenv("DUCKDB_PATH", _DUCKDB_PATH))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


async def save_signal(signal: SignalOutput) -> int:
    """Insert a signal row and return its new id."""
    from src.db.writer import execute_write_returning

    rows = await execute_write_returning(
        """
        INSERT INTO signals (
            ticker, direction, conviction,
            suggested_position_size, var_95_1d,
            key_catalysts, risk_flags, debate_transcript, rationale,
            stop_loss, take_profit, kelly_fraction
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING id
        """,
        [
            signal.ticker,
            signal.direction,
            signal.conviction,
            signal.suggested_position_size,
            signal.var_95_1d,
            json.dumps(signal.key_catalysts),
            json.dumps(signal.risk_flags),
            signal.debate_transcript,
            signal.rationale,
            signal.stop_loss_pct,
            signal.take_profit_pct,
            signal.kelly_fraction,
        ],
    )
    return int(rows[0][0])


def get_last_two_signals_sync(ticker: str, max_age_days: int = 7) -> list[SignalOutput]:
    """Return the two most recent signals for ticker within max_age_days, newest first."""
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=max_age_days)
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        rows = conn.execute(
            """
            SELECT id, ticker, direction, conviction,
                   suggested_position_size, var_95_1d,
                   key_catalysts, risk_flags, debate_transcript, rationale,
                   stop_loss, take_profit, kelly_fraction
            FROM signals
            WHERE ticker = ? AND created_at >= ?
            ORDER BY created_at DESC
            LIMIT 2
            """,
            [ticker.upper(), cutoff],
        ).fetchall()
    finally:
        conn.close()

    def _to_output(row):
        def _parse(v):
            if isinstance(v, str):
                try:
                    return json.loads(v)
                except Exception:
                    return []
            return v or []

        (sid, tkr, direction, conviction,
         pos_size, var_95, key_cats, risk_flags,
         debate, rationale, stop_loss, take_profit, kelly) = row
        return SignalOutput(
            id=sid, ticker=tkr, direction=direction, conviction=conviction,
            suggested_position_size=pos_size or 0.0, var_95_1d=var_95 or 0.0,
            key_catalysts=_parse(key_cats), risk_flags=_parse(risk_flags),
            debate_transcript=debate, rationale=rationale or "",
            stop_loss_pct=stop_loss or 0.0, take_profit_pct=take_profit or 0.0,
            kelly_fraction=kelly or 0.0,
        )

    return [_to_output(r) for r in rows]


def get_latest_signal_sync(ticker: str, max_age_days: int = 7) -> SignalOutput | None:
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=max_age_days)
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT id, ticker, direction, conviction,
                   suggested_position_size, var_95_1d,
                   key_catalysts, risk_flags, debate_transcript, rationale,
                   stop_loss, take_profit, kelly_fraction
            FROM signals
            WHERE ticker = ? AND created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            [ticker.upper(), cutoff],
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None

    def _parse(v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return []
        return v or []

    (sid, tkr, direction, conviction,
     pos_size, var_95, key_cats, risk_flags,
     debate, rationale, stop_loss, take_profit, kelly) = row

    return SignalOutput(
        id=sid,
        ticker=tkr,
        direction=direction,
        conviction=conviction,
        suggested_position_size=pos_size or 0.0,
        var_95_1d=var_95 or 0.0,
        key_catalysts=_parse(key_cats),
        risk_flags=_parse(risk_flags),
        debate_transcript=debate,
        rationale=rationale or "",
        stop_loss_pct=stop_loss or 0.0,
        take_profit_pct=take_profit or 0.0,
        kelly_fraction=kelly or 0.0,
    )


def get_signal_accuracy_sync(ticker: str) -> dict:
    """Return directional accuracy stats for a ticker from graded post_mortems."""
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS graded_count,
                SUM(CASE WHEN directional_correct = TRUE THEN 1 ELSE 0 END) AS correct_count
            FROM post_mortems
            WHERE ticker = ? AND graded_at IS NOT NULL
            """,
            [ticker.upper()],
        ).fetchone()
    finally:
        conn.close()

    graded_count = int(row[0]) if row and row[0] else 0
    correct_count = int(row[1]) if row and row[1] else 0

    if graded_count == 0:
        return {
            "ticker": ticker.upper(),
            "accuracy": None,
            "graded_count": 0,
            "correct_count": 0,
            "message": "No graded signals yet",
        }

    return {
        "ticker": ticker.upper(),
        "accuracy": round(correct_count / graded_count, 4),
        "graded_count": graded_count,
        "correct_count": correct_count,
        "message": None,
    }


def get_accuracy_dashboard_sync(days: int = 90) -> dict:
    """Return aggregate accuracy stats across all tickers for the last N days."""
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        total_row = conn.execute(
            "SELECT COUNT(*) FROM signals WHERE created_at >= ?",
            [cutoff],
        ).fetchone()

        graded_row = conn.execute(
            """
            SELECT
                COUNT(*) AS graded,
                SUM(CASE WHEN directional_correct = TRUE THEN 1 ELSE 0 END) AS correct
            FROM post_mortems
            WHERE graded_at IS NOT NULL AND created_at >= ?
            """,
            [cutoff],
        ).fetchone()

        ticker_rows = conn.execute(
            """
            SELECT
                ticker,
                COUNT(*) AS graded_count,
                SUM(CASE WHEN directional_correct = TRUE THEN 1 ELSE 0 END) AS correct_count
            FROM post_mortems
            WHERE graded_at IS NOT NULL AND created_at >= ?
            GROUP BY ticker
            ORDER BY graded_count DESC
            """,
            [cutoff],
        ).fetchall()
    finally:
        conn.close()

    total_signals = int(total_row[0]) if total_row and total_row[0] else 0
    graded_signals = int(graded_row[0]) if graded_row and graded_row[0] else 0
    correct = int(graded_row[1]) if graded_row and graded_row[1] else 0
    overall_accuracy = round(correct / graded_signals, 4) if graded_signals > 0 else None

    per_ticker = [
        {
            "ticker": r[0],
            "graded_count": int(r[1]),
            "accuracy": round(int(r[2]) / int(r[1]), 4) if r[1] else None,
        }
        for r in ticker_rows
    ]

    return {
        "days": days,
        "total_signals": total_signals,
        "graded_signals": graded_signals,
        "overall_accuracy": overall_accuracy,
        "per_ticker": per_ticker,
    }
