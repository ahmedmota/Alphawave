"""Shared FastAPI dependencies and helpers."""

import os
import re

from fastapi import Header, HTTPException

_INTERNAL_SECRET = os.environ.get("INTERNAL_API_SECRET", "")
_TICKER_RE = re.compile(r"^[A-Z]{1,6}$")


async def require_internal_secret(
    x_internal_secret: str = Header(..., alias="X-Internal-Secret"),
) -> None:
    """Guard for internal-only routes. Set INTERNAL_API_SECRET in .env."""
    if not _INTERNAL_SECRET or x_internal_secret != _INTERNAL_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")


def validate_ticker(raw: str) -> str:
    """Normalise and whitelist-check a ticker symbol."""
    normalized = raw.strip().upper()
    if not _TICKER_RE.match(normalized):
        raise HTTPException(status_code=422, detail="Invalid ticker symbol")
    return normalized
