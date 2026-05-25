from fastapi import APIRouter, Depends, HTTPException, Query, Request
from loguru import logger

from src.api.deps import require_internal_secret, validate_ticker
from src.api.rate_limit import limiter
from src.data.market import fetch_ohlcv
from src.db.writer import execute_write_many

router = APIRouter()

_INSERT_OHLCV = """
INSERT INTO ohlcv (ticker, date, open, high, low, close, volume, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (ticker, date) DO NOTHING
"""


@router.post("/api/v1/internal/ingest", dependencies=[Depends(require_internal_secret)])
@limiter.limit("60/minute")
async def ingest_ohlcv(
    request: Request,
    ticker: str = Query(..., description="Stock ticker, e.g. AAPL"),
):
    ticker = validate_ticker(ticker)
    logger.info(f"OHLCV ingest: {ticker}")

    try:
        rows, source = await fetch_ohlcv(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error(f"Fetch failed for {ticker}: {exc}")
        raise HTTPException(status_code=502, detail="Data fetch failed — see server logs")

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
        raise HTTPException(status_code=500, detail="DB write failed — see server logs")

    return {"status": "ok", "ticker": ticker, "rows": len(rows), "source": source}
