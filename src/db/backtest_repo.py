"""
DuckDB repository for backtest_results.

Reads:  duckdb.connect(read_only=True)
Writes: writer.execute_write_returning (serialised under asyncio lock)
"""

import json
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import duckdb

from src.db.schema import _DB_PATH
from src.db.writer import execute_write_returning
from src.models.backtest_schemas import BacktestResult, EquityPoint


def _db_path() -> str:
    return str(Path(os.getenv("DUCKDB_PATH", str(_DB_PATH))))


def _row_to_result(row: tuple) -> BacktestResult:
    """Convert a DB row (id, ticker, strategy, params, total_return, sharpe_ratio,
    max_drawdown, win_rate, metrics) → BacktestResult."""
    (
        row_id, ticker, strategy, params_json,
        total_return, sharpe_ratio, max_drawdown, win_rate,
        metrics_json,
    ) = row
    params = json.loads(params_json) if isinstance(params_json, str) else params_json
    m = json.loads(metrics_json) if isinstance(metrics_json, str) else metrics_json

    equity_raw = m.get("equity_curve", [])
    equity_curve = [
        EquityPoint(date=p["date"], value=p["value"], benchmark=p.get("benchmark", p["value"])) for p in equity_raw
    ]

    return BacktestResult(
        id=row_id,
        ticker=ticker,
        strategy_type=strategy,
        params=params,
        total_return=total_return,
        annualized_return=m.get("annualized_return", 0.0),
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=m.get("sortino_ratio", 0.0),
        max_drawdown=max_drawdown,
        win_rate=win_rate,
        profit_factor=m.get("profit_factor", 0.0),
        num_trades=m.get("num_trades", 0),
        avg_trade_return=m.get("avg_trade_return", 0.0),
        benchmark_return=m.get("benchmark_return", 0.0),
        outperformance=m.get("outperformance", 0.0),
        equity_curve=equity_curve,
        start_date=m.get("start_date", ""),
        end_date=m.get("end_date", ""),
        warning=m.get("warning"),
    )


async def save_backtest(result: BacktestResult) -> int:
    """Persist a BacktestResult to DuckDB; return the assigned id."""
    metrics = {
        "annualized_return": result.annualized_return,
        "sortino_ratio": result.sortino_ratio,
        "profit_factor": result.profit_factor,
        "num_trades": result.num_trades,
        "avg_trade_return": result.avg_trade_return,
        "benchmark_return": result.benchmark_return,
        "outperformance": result.outperformance,
        "equity_curve": [p.model_dump() for p in result.equity_curve],
        "start_date": result.start_date,
        "end_date": result.end_date,
        "warning": result.warning,
    }
    rows = await execute_write_returning(
        """
        INSERT INTO backtest_results
            (ticker, strategy, params, total_return, sharpe_ratio, max_drawdown, win_rate, metrics)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING id
        """,
        [
            result.ticker,
            result.strategy_type,
            json.dumps(result.params),
            result.total_return,
            result.sharpe_ratio,
            result.max_drawdown,
            result.win_rate,
            json.dumps(metrics),
        ],
    )
    return rows[0][0]


def get_backtest_by_id(backtest_id: int) -> Optional[BacktestResult]:
    """Retrieve a backtest by primary key."""
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT id, ticker, strategy, params, total_return, sharpe_ratio,
                   max_drawdown, win_rate, metrics
            FROM backtest_results WHERE id = ?
            """,
            [backtest_id],
        ).fetchone()
    finally:
        conn.close()
    return _row_to_result(row) if row else None


def get_latest_backtest(ticker: str, max_age_days: int = 30) -> Optional[BacktestResult]:
    """Return the most recent backtest for a ticker within max_age_days, or None."""
    cutoff = (date.today() - timedelta(days=max_age_days)).isoformat()
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT id, ticker, strategy, params, total_return, sharpe_ratio,
                   max_drawdown, win_rate, metrics
            FROM backtest_results
            WHERE ticker = ? AND created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            [ticker, cutoff],
        ).fetchone()
    finally:
        conn.close()
    return _row_to_result(row) if row else None
