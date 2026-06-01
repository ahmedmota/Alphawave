"""Notification preferences DuckDB repository — W13.4."""

import os
from pathlib import Path
from typing import Any

import duckdb

from src.db.schema import _DB_PATH
from src.models.notification_schemas import NotificationPreferences


def _db_path() -> str:
    path = Path(os.getenv("DUCKDB_PATH", str(_DB_PATH)))
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


def _row_to_prefs(row: tuple) -> dict[str, Any]:
    return {
        "id": row[0],
        "email_address": row[1],
        "email_enabled": bool(row[2]),
        "webhook_url": row[3],
        "webhook_secret": row[4],
        "webhook_enabled": bool(row[5]),
        "min_conviction_for_alert": row[6] if row[6] is not None else 0.6,
        "digest_time_local": row[7] if row[7] is not None else "07:00",
        "timezone": row[8] if row[8] is not None else "America/New_York",
    }


def save_preferences(prefs: NotificationPreferences) -> dict[str, Any]:
    """Upsert notification preferences; return the stored row as a dict."""
    conn = duckdb.connect(_db_path())
    try:
        conn.execute(
            """
            INSERT INTO notification_preferences
                (email_address, digest_enabled, webhook_url, webhook_secret,
                 webhook_enabled, min_conviction_for_alert, digest_time_local, timezone)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (email_address) DO UPDATE SET
                digest_enabled          = EXCLUDED.digest_enabled,
                webhook_url             = EXCLUDED.webhook_url,
                webhook_secret          = EXCLUDED.webhook_secret,
                webhook_enabled         = EXCLUDED.webhook_enabled,
                min_conviction_for_alert= EXCLUDED.min_conviction_for_alert,
                digest_time_local       = EXCLUDED.digest_time_local,
                timezone                = EXCLUDED.timezone
            """,
            [
                prefs.email_address,
                prefs.email_enabled,
                prefs.webhook_url,
                prefs.webhook_secret,
                prefs.webhook_enabled,
                prefs.min_conviction_for_alert,
                prefs.digest_time_local,
                prefs.timezone,
            ],
        )
        row = conn.execute(
            """
            SELECT id, email_address, digest_enabled, webhook_url, webhook_secret,
                   webhook_enabled, min_conviction_for_alert, digest_time_local, timezone
            FROM notification_preferences
            WHERE email_address = ?
            """,
            [prefs.email_address],
        ).fetchone()
    finally:
        conn.close()
    return _row_to_prefs(row)


def get_preferences() -> dict[str, Any] | None:
    """Return the first notification preferences row, or None if none saved."""
    conn = duckdb.connect(_db_path(), read_only=True)
    try:
        row = conn.execute(
            """
            SELECT id, email_address, digest_enabled, webhook_url, webhook_secret,
                   webhook_enabled, min_conviction_for_alert, digest_time_local, timezone
            FROM notification_preferences
            ORDER BY id
            LIMIT 1
            """
        ).fetchone()
    finally:
        conn.close()
    return _row_to_prefs(row) if row else None
