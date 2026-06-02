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


async def add_to_watchlist(ticker: str, notes: str | None = None) -> dict[str, Any]:
    """Upsert a ticker into the watchlist; return the row as a dict."""
    from src.db.writer import execute_write_returning

    upper = ticker.upper()
    rows = await execute_write_returning(
        """
        INSERT INTO watchlist (ticker, notes)
        VALUES (?, ?)
        ON CONFLICT (ticker) DO UPDATE SET notes = EXCLUDED.notes
        RETURNING id, ticker, notes, added_at, last_research_at
        """,
        [upper, notes],
    )
    return _row_to_dict(rows[0]) if rows else {}


async def remove_from_watchlist(ticker: str) -> bool:
    """Delete a ticker from the watchlist; return True if it existed."""
    from src.db.writer import execute_write_returning

    upper = ticker.upper()
    rows = await execute_write_returning(
        "DELETE FROM watchlist WHERE ticker = ? RETURNING id",
        [upper],
    )
    return len(rows) > 0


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


async def update_last_research(ticker: str) -> None:
    """Stamp last_research_at = now(UTC) for the given ticker."""
    from src.db.writer import execute_write

    await execute_write(
        "UPDATE watchlist SET last_research_at = ? WHERE ticker = ?",
        [datetime.now(tz=timezone.utc), ticker.upper()],
    )
