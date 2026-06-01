"""
Backtest endpoints — Phase 2 W7.4, W7.5.

POST /api/v1/backtest      → run momentum backtest, persist, return BacktestResult
GET  /api/v1/backtest/{id} → retrieve stored BacktestResult by id
POST /api/v1/backtest/grid → grid search over parameter combinations (W9.1)
"""

import asyncio
import time

import duckdb
import pandas as pd
from fastapi import APIRouter, HTTPException, Request, Response

from src.api.deps import validate_ticker
from src.api.rate_limit import limiter
from src.db.backtest_repo import get_backtest_by_id, save_backtest
from src.db.writer import execute_write_many
from src.models.backtest_schemas import (
    BacktestParameters,
    BacktestResult,
    GridSearchRequest,
    GridSearchResult,
)
from src.quant.backtest import _MIN_REQUIRED_DAYS, run_momentum_backtest

router = APIRouter()

# Limit concurrent VectorBT runs to avoid saturating CPU on a dev laptop.
# Grid search fires up to 16 combinations; without this they all run at once.
_BACKTEST_SEM = asyncio.Semaphore(2)

_INSERT_OHLCV = """
INSERT INTO ohlcv (ticker, date, open, high, low, close, volume, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (ticker, date) DO NOTHING
"""


def _db_path() -> str:
    import os
    return os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")


def _read_ohlcv_sync(ticker: str) -> pd.DataFrame:
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        rows = conn.execute(
            "SELECT date, open, high, low, close, volume FROM ohlcv "
            "WHERE ticker = ? ORDER BY date",
            [ticker],
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")
    return df


async def _ensure_ohlcv(ticker: str) -> pd.DataFrame:
    from src.data.market import fetch_ohlcv
    from loguru import logger

    df = await asyncio.to_thread(_read_ohlcv_sync, ticker)
    if len(df) >= _MIN_REQUIRED_DAYS:
        return df
    logger.info(f"Backtest: {ticker} has {len(df)} bars — ingesting")
    rows, _ = await fetch_ohlcv(ticker)
    if rows:
        params = [
            [r.ticker, r.date, r.open, r.high, r.low, r.close, r.volume, r.source]
            for r in rows
        ]
        await execute_write_many(_INSERT_OHLCV, params)
    return await asyncio.to_thread(_read_ohlcv_sync, ticker)


@router.post("/api/v1/backtest", response_model=BacktestResult)
@limiter.limit("30/minute")
async def run_backtest_endpoint(
    request: Request, response: Response, params: BacktestParameters
) -> BacktestResult:
    ticker = validate_ticker(params.ticker)
    t0 = time.monotonic()

    price_data = await _ensure_ohlcv(ticker)
    if price_data.empty:
        raise HTTPException(
            status_code=422,
            detail={"code": "INSUFFICIENT_DATA", "message": f"No OHLCV data for {ticker}"},
        )

    try:
        async with _BACKTEST_SEM:
            result = await asyncio.to_thread(
                run_momentum_backtest,
                price_data,
                params.lookback_months,
                params.holding_days,
                params.entry_threshold,
                params.initial_capital,
                params.start_date,
                params.end_date,
            )
    except ValueError as exc:
        msg = str(exc)
        if "INSUFFICIENT_DATA" in msg:
            raise HTTPException(status_code=422, detail={"code": "INSUFFICIENT_DATA", "message": msg})
        raise HTTPException(status_code=400, detail=str(exc))

    result.ticker = ticker
    result_id = await save_backtest(result)
    result.id = result_id

    duration_ms = int((time.monotonic() - t0) * 1000)
    response.headers["X-Backtest-Duration-Ms"] = str(duration_ms)

    return result


@router.get("/api/v1/backtest/{backtest_id}", response_model=BacktestResult)
@limiter.limit("60/minute")
async def get_backtest_endpoint(request: Request, backtest_id: int) -> BacktestResult:
    result = await asyncio.to_thread(get_backtest_by_id, backtest_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Backtest {backtest_id} not found")
    return result


@router.post("/api/v1/backtest/grid", response_model=GridSearchResult)
@limiter.limit("30/minute")
async def run_grid_search_endpoint(
    request: Request, params: GridSearchRequest
) -> GridSearchResult:
    ticker = validate_ticker(params.ticker)

    if len(params.lookback_months) * len(params.holding_days) > 16:
        raise HTTPException(
            status_code=422,
            detail="Grid search limited to 16 combinations (4×4 max)",
        )

    price_data = await _ensure_ohlcv(ticker)
    if price_data.empty:
        raise HTTPException(
            status_code=422,
            detail={"code": "INSUFFICIENT_DATA", "message": f"No OHLCV data for {ticker}"},
        )

    combos = [
        (lm, hd)
        for lm in params.lookback_months
        for hd in params.holding_days
    ]

    async def _run_one(lookback: int, holding: int) -> BacktestResult:
        try:
            async with _BACKTEST_SEM:
                result = await asyncio.to_thread(
                    run_momentum_backtest,
                    price_data,
                    lookback,
                    holding,
                    params.entry_threshold,
                )
            result.ticker = ticker
            result_id = await save_backtest(result)
            result.id = result_id
            return result
        except ValueError as exc:
            if "INSUFFICIENT_DATA" not in str(exc):
                raise
            # Return a zero-result only for insufficient-data combos
            return BacktestResult(
                ticker=ticker,
                strategy_type="momentum",
                params={"lookback_months": lookback, "holding_days": holding},
                total_return=0.0, annualized_return=0.0, sharpe_ratio=0.0,
                sortino_ratio=0.0, max_drawdown=0.0, win_rate=0.0,
                profit_factor=0.0, num_trades=0, avg_trade_return=0.0,
                benchmark_return=0.0, outperformance=0.0, equity_curve=[],
                start_date="", end_date="",
                warning="Insufficient data for this parameter combination",
            )

    results = await asyncio.gather(*[_run_one(lm, hd) for lm, hd in combos])

    valid = [r for r in results if r.num_trades > 0]
    best_params: dict = {}
    if valid:
        best = max(valid, key=lambda r: r.sharpe_ratio)
        best_params = best.params

    return GridSearchResult(
        ticker=ticker,
        results=list(results),
        best_sharpe_params=best_params,
    )
