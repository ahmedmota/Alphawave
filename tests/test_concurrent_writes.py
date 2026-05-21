"""
Acceptance test for W2.2: two concurrent DuckDB writes must both
complete without a lock exception, and both rows must be present.

Run with:  python tests/test_concurrent_writes.py
"""

import asyncio
import os
import sys
from pathlib import Path

# Ensure project root is on the path when run as a script.
sys.path.insert(0, str(Path(__file__).parent.parent))

import duckdb

TEST_DB = "./data/test_concurrent_writes.db"


async def _write_row(writer_id: int) -> None:
    # Import after env var is set so writer picks up the test path.
    from src.db.writer import execute_write

    await execute_write(
        "INSERT INTO watchlist (ticker, notes) VALUES (?, ?)",
        [f"TEST{writer_id}", f"concurrent writer {writer_id}"],
    )


async def run() -> None:
    os.environ["DUCKDB_PATH"] = TEST_DB
    db_file = Path(TEST_DB)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    if db_file.exists():
        db_file.unlink()

    from src.db.schema import init_db

    init_db(TEST_DB)

    await asyncio.gather(_write_row(1), _write_row(2))

    conn = duckdb.connect(TEST_DB)
    rows = conn.execute(
        "SELECT ticker FROM watchlist WHERE ticker LIKE 'TEST%' ORDER BY ticker"
    ).fetchall()
    conn.close()
    db_file.unlink()

    assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}: {rows}"
    print(f"✓ Concurrent writes: {len(rows)}/2 rows committed without lock exception")


if __name__ == "__main__":
    asyncio.run(run())
    sys.exit(0)
