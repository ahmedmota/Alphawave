"""Signal DuckDB repository — W12.4."""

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


def save_signal_sync(signal: SignalOutput) -> int:
    """Insert a signal row and return its new id."""
    conn = duckdb.connect(_db_path())
    try:
        row = conn.execute(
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
        ).fetchone()
    finally:
        conn.close()
    return int(row[0])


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
