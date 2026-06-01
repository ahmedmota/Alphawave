"""Watchlist DuckDB repository — W13.1."""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

from src.db.schema import _DB_PATH


def _db_path() -> str:
    path = Path(os.getenv("DUCKDB_PATH", str(_DB_PATH)))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


def _row_to_dict(row: tuple) -> dict[str, Any]:
    return {
        "id": row[0],
        "ticker": row[1],
        "notes": row[2],
        "added_at": row[3].isoformat() if row[3] else None,
        "last_research_at": row[4].isoformat() if row[4] else None,
    }


def add_to_watchlist(ticker: str, notes: str | None = None) -> dict[str, Any]:
    """Upsert a ticker into the watchlist; return the row as a dict."""
    upper = ticker.upper()
    conn = duckdb.connect(_db_path())
    try:
        conn.execute(
            """
            INSERT INTO watchlist (ticker, notes)
            VALUES (?, ?)
            ON CONFLICT (ticker) DO UPDATE SET notes = EXCLUDED.notes
            """,
            [upper, notes],
        )
        row = conn.execute(
            "SELECT id, ticker, notes, added_at, last_research_at FROM watchlist WHERE ticker = ?",
            [upper],
        ).fetchone()
    finally:
        conn.close()
    return _row_to_dict(row)


def remove_from_watchlist(ticker: str) -> bool:
    """Delete a ticker from the watchlist; return True if it existed."""
    upper = ticker.upper()
    conn = duckdb.connect(_db_path())
    try:
        existing = conn.execute(
            "SELECT id FROM watchlist WHERE ticker = ?", [upper]
        ).fetchone()
        if existing is None:
            return False
        conn.execute("DELETE FROM watchlist WHERE ticker = ?", [upper])
    finally:
        conn.close()
    return True


def list_watchlist() -> list[dict[str, Any]]:
    """Return all watchlist entries ordered by added_at descending."""
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        rows = conn.execute(
            """
            SELECT id, ticker, notes, added_at, last_research_at
            FROM watchlist
            ORDER BY added_at DESC
            """,
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_dict(r) for r in rows]


def update_last_research(ticker: str) -> None:
    """Stamp last_research_at = now(UTC) for the given ticker."""
    conn = duckdb.connect(_db_path())
    try:
        conn.execute(
            "UPDATE watchlist SET last_research_at = ? WHERE ticker = ?",
            [datetime.now(tz=timezone.utc), ticker.upper()],
        )
    finally:
        conn.close()
