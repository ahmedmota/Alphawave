"""
Notification preferences API routes — W13.4 + W13.5.

POST /api/v1/notifications/preferences  → save preferences
GET  /api/v1/notifications/preferences  → get preferences
GET  /api/v1/notifications/unsubscribe  → one-click unsubscribe via signed token
"""

import asyncio

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from src.api.rate_limit import limiter
from src.db.notification_repo import get_preferences, save_preferences
from src.models.notification_schemas import NotificationPreferences

router = APIRouter()


@router.post("/api/v1/notifications/preferences")
@limiter.limit("30/minute")
async def upsert_preferences(
    request: Request, prefs: NotificationPreferences
) -> dict:
    result = await asyncio.to_thread(save_preferences, prefs)
    return result


@router.get("/api/v1/notifications/preferences")
@limiter.limit("60/minute")
async def retrieve_preferences(request: Request) -> dict:
    result = await asyncio.to_thread(get_preferences)
    if result is None:
        raise HTTPException(status_code=404, detail="No preferences saved yet")
    return result


@router.get("/api/v1/notifications/unsubscribe", response_class=HTMLResponse)
@limiter.limit("20/minute")
async def unsubscribe(
    request: Request,
    token: str = Query(..., description="Signed unsubscribe token"),
) -> HTMLResponse:
    from src.jobs.digest import verify_unsubscribe_token

    email = verify_unsubscribe_token(token)
    if not email:
        raise HTTPException(status_code=400, detail="Invalid or expired unsubscribe token")

    from src.db.notification_repo import save_preferences
    from src.models.notification_schemas import NotificationPreferences

    existing = await asyncio.to_thread(get_preferences)
    if existing and existing.get("email_address") == email:
        updated = NotificationPreferences(
            email_address=email,
            email_enabled=False,
            min_conviction_for_alert=existing.get("min_conviction_for_alert", 0.6),
            digest_time_local=existing.get("digest_time_local", "07:00"),
            timezone=existing.get("timezone", "America/New_York"),
            webhook_url=existing.get("webhook_url"),
            webhook_secret=existing.get("webhook_secret"),
            webhook_enabled=existing.get("webhook_enabled", False),
        )
        await asyncio.to_thread(save_preferences, updated)

    return HTMLResponse(
        content="<html><body><h2>Unsubscribed</h2>"
        f"<p>{email} has been removed from the digest mailing list.</p></body></html>",
        status_code=200,
    )
