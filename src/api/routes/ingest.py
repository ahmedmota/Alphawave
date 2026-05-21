from fastapi import APIRouter, HTTPException, Query
from loguru import logger

from src.data.market import fetch_ohlcv
from src.db.writer import execute_write_many

router = APIRouter()

_INSERT_OHLCV = """
INSERT INTO ohlcv (ticker, date, open, high, low, close, volume, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (ticker, date) DO NOTHING
"""


@router.post("/api/v1/internal/ingest")
async def ingest_ohlcv(
    ticker: str = Query(..., description="Stock ticker, e.g. AAPL"),
):
    ticker = ticker.upper().strip()
    logger.info(f"OHLCV ingest: {ticker}")

    try:
        rows, source = await fetch_ohlcv(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error(f"Fetch failed for {ticker}: {exc}")
        raise HTTPException(status_code=502, detail=f"Data fetch failed: {exc}")

    if not rows:
        raise HTTPException(status_code=404, detail=f"No OHLCV data for {ticker}")

    params = [
        [r.ticker, r.date, r.open, r.high, r.low, r.close, r.volume, r.source]
        for r in rows
    ]

    try:
        await execute_write_many(_INSERT_OHLCV, params)
    except Exception as exc:
        logger.error(f"DB write failed for {ticker}: {exc}")
        raise HTTPException(status_code=500, detail=f"DB write failed: {exc}")

    return {"status": "ok", "ticker": ticker, "rows": len(rows), "source": source}
