"""
Reports history endpoint — W6.1.

GET /api/v1/reports            → paginated list of all research reports
GET /api/v1/reports?ticker=AAPL → filtered by ticker
GET /api/v1/reports/{id}       → full report by id
"""

import json
import os
from typing import Optional

import duckdb
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from src.api.rate_limit import limiter

router = APIRouter()

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./data/quant_terminal.db")


class ReportSummary(BaseModel):
    id: int
    ticker: str
    coverage_score: float
    gap_count: int
    directional_view: Optional[str] = None
    conviction: Optional[float] = None
    created_at: str


class ReportDetail(ReportSummary):
    gaps_detected: list
    red_flags: list
    what_to_investigate_next: list


class ReportsResponse(BaseModel):
    reports: list[ReportSummary]
    total: int
    page: int
    page_size: int


def _get_conn():
    return duckdb.connect(_DUCKDB_PATH, read_only=True)


@router.get("/api/v1/reports", response_model=ReportsResponse)
@limiter.limit("30/minute")
async def list_reports(
    request: Request,
    ticker: Optional[str] = Query(None, description="Filter by ticker symbol"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ReportsResponse:
    offset = (page - 1) * page_size

    ticker_filter = ticker.upper() if ticker else None

    conn = _get_conn()
    try:
        if ticker_filter:
            total_row = conn.execute(
                "SELECT COUNT(*) FROM research_reports WHERE ticker = ?",
                [ticker_filter],
            ).fetchone()
            rows = conn.execute(
                """
                SELECT id, ticker, coverage_score, gaps_detected,
                       directional_view, created_at
                FROM research_reports
                WHERE ticker = ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                [ticker_filter, page_size, offset],
            ).fetchall()
        else:
            total_row = conn.execute(
                "SELECT COUNT(*) FROM research_reports"
            ).fetchone()
            rows = conn.execute(
                """
                SELECT id, ticker, coverage_score, gaps_detected,
                       directional_view, created_at
                FROM research_reports
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                [page_size, offset],
            ).fetchall()
    finally:
        conn.close()

    total = total_row[0] if total_row else 0

    summaries = []
    for row in rows:
        rid, tkr, coverage, gaps_json, dv_json, created = row
        gaps = json.loads(gaps_json) if isinstance(gaps_json, str) else (gaps_json or [])
        dv = json.loads(dv_json) if isinstance(dv_json, str) else dv_json
        summaries.append(
            ReportSummary(
                id=rid,
                ticker=tkr,
                coverage_score=coverage,
                gap_count=len(gaps),
                directional_view=dv.get("direction") if dv else None,
                conviction=dv.get("conviction") if dv else None,
                created_at=str(created),
            )
        )

    return ReportsResponse(
        reports=summaries,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/api/v1/reports/{report_id}", response_model=ReportDetail)
@limiter.limit("30/minute")
async def get_report(request: Request, report_id: int) -> ReportDetail:
    conn = _get_conn()
    try:
        row = conn.execute(
            """
            SELECT id, ticker, coverage_score, gaps_detected, red_flags,
                   what_to_investigate_next, directional_view, created_at
            FROM research_reports
            WHERE id = ?
            """,
            [report_id],
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    rid, tkr, coverage, gaps_json, rf_json, wti_json, dv_json, created = row

    def _parse(val):
        if isinstance(val, str):
            return json.loads(val)
        return val or []

    gaps = _parse(gaps_json)
    red_flags = _parse(rf_json)
    wti = _parse(wti_json)
    dv = _parse(dv_json) if dv_json else None

    return ReportDetail(
        id=rid,
        ticker=tkr,
        coverage_score=coverage,
        gap_count=len(gaps),
        directional_view=dv.get("direction") if dv else None,
        conviction=dv.get("conviction") if dv else None,
        created_at=str(created),
        gaps_detected=gaps,
        red_flags=red_flags,
        what_to_investigate_next=wti,
    )
