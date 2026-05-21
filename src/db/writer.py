"""
Serialised DuckDB write access.

DuckDB allows only one writer at a time. All write operations in this
codebase must go through execute_write / execute_write_many below.
Direct duckdb.connect().execute() calls that mutate data are forbidden
outside this module.
"""

import asyncio
import os
from pathlib import Path
from typing import Any

import duckdb

from src.db.schema import _DB_PATH

_write_lock = asyncio.Lock()


def _db_path() -> str:
    path = Path(os.getenv("DUCKDB_PATH", str(_DB_PATH)))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


async def execute_write(sql: str, params: list[Any] | None = None) -> None:
    """Execute a single write statement under the global write lock."""
    async with _write_lock:
        conn = duckdb.connect(_db_path())
        try:
            conn.execute(sql, params or [])
        finally:
            conn.close()


async def execute_write_returning(
    sql: str, params: list[Any] | None = None
) -> list[tuple]:
    """Execute a write statement and return the result rows."""
    async with _write_lock:
        conn = duckdb.connect(_db_path())
        try:
            return conn.execute(sql, params or []).fetchall()
        finally:
            conn.close()


async def execute_write_many(sql: str, rows: list[list[Any]]) -> None:
    """Execute the same write statement for multiple rows under one lock."""
    async with _write_lock:
        conn = duckdb.connect(_db_path())
        try:
            for row in rows:
                conn.execute(sql, row)
        finally:
            conn.close()
