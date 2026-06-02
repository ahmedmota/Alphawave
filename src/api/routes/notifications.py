"""
Notification preferences API routes — W13.4 / W13.5 / W14.3.

POST /api/v1/notifications/preferences      → save preferences
GET  /api/v1/notifications/preferences      → get preferences
GET  /api/v1/notifications/unsubscribe      → one-click unsubscribe via signed token
POST /api/v1/notifications/test-webhook     → send a test payload to configured webhook URL
POST /api/v1/notifications/test-digest      → send a test digest email immediately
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
    if prefs.webhook_url:
        from src.jobs.webhook import is_safe_webhook_url
        if not is_safe_webhook_url(prefs.webhook_url):
            raise HTTPException(status_code=422, detail="webhook_url blocked by SSRF protection")
    result = await save_preferences(prefs)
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
        await save_preferences(updated)

    import html as _html
    return HTMLResponse(
        content="<html><body><h2>Unsubscribed</h2>"
        f"<p>{_html.escape(email)} has been removed from the digest mailing list.</p></body></html>",
        status_code=200,
    )


@router.post("/api/v1/notifications/test-webhook")
@limiter.limit("5/minute")
async def test_webhook(request: Request) -> dict:
    """Send a test payload to the configured webhook URL and return the response status."""
    prefs = await asyncio.to_thread(get_preferences)
    if prefs is None:
        raise HTTPException(status_code=404, detail="No notification preferences saved yet")

    webhook_url = prefs.get("webhook_url")
    if not webhook_url:
        raise HTTPException(status_code=422, detail="No webhook_url configured in preferences")

    from src.jobs.webhook import is_safe_webhook_url, _sign_body
    if not is_safe_webhook_url(webhook_url):
        raise HTTPException(status_code=422, detail="webhook_url blocked by SSRF protection")

    import json
    import httpx

    webhook_secret = prefs.get("webhook_secret") or ""
    payload = {"event": "test", "message": "AI Quant Terminal webhook test"}
    body = json.dumps(payload, separators=(",", ":"))
    signature = _sign_body(body, webhook_secret)

    headers = {
        "Content-Type": "application/json",
        "X-Signature-256": signature,
        "User-Agent": "AI-Quant-Terminal/1.0",
    }

    try:
        async with httpx.AsyncClient(trust_env=False, timeout=10.0) as client:
            resp = await client.post(webhook_url, content=body, headers=headers)
        return {"status_code": resp.status_code, "response_body": resp.text[:500]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Webhook delivery failed: {exc}")


@router.post("/api/v1/notifications/test-digest")
@limiter.limit("3/minute")
async def test_digest(request: Request, body: dict = {}) -> dict:
    """Send a test digest email immediately to the configured address."""
    email = (body.get("email") or "").strip() if body else ""

    prefs = await asyncio.to_thread(get_preferences)
    if not email:
        if prefs is None:
            raise HTTPException(status_code=404, detail="No preferences saved and no email provided")
        email = prefs.get("email_address", "")

    if not email:
        raise HTTPException(status_code=422, detail="email address required")

    resend_key = __import__("os").getenv("RESEND_API_KEY", "").strip()
    if not resend_key:
        raise HTTPException(status_code=503, detail="RESEND_API_KEY not configured")

    from src.jobs.digest import build_digest_payload, generate_unsubscribe_token
    import resend  # type: ignore[import]

    changes = [
        {"ticker": "AAPL", "old_direction": "HOLD", "new_direction": "BUY",
         "conviction": 0.72, "signal_id": 0},
    ]
    token = generate_unsubscribe_token(email)
    payload = build_digest_payload(email, changes, token)

    resend.api_key = resend_key
    resend.Emails.send(payload)
    return {"sent": True, "email": email}
