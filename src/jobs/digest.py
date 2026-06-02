"""
Email digest job + unsubscribe token utilities — W13.5 / W14.6 / W14.7.

Token format:
    base64url(email) + "." + base64url(timestamp_iso) + "." + hmac_hex[:32]

The HMAC key comes from UNSUBSCRIBE_SECRET env var (fall back to a dev default
that is NOT safe for production — set the env var before deploying).
"""

import base64
import hashlib
import hmac
import os
from datetime import datetime, timezone
from typing import Any

_SECRET = os.getenv("UNSUBSCRIBE_SECRET", "dev-unsub-secret-change-in-prod").encode()


# ── Token helpers (W13.5) ──────────────────────────────────────────────────────

def _b64_encode(s: str) -> str:
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def _b64_decode(s: str) -> str:
    # Restore stripped padding
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.urlsafe_b64decode(s).decode()


def _sign(payload: str) -> str:
    return hmac.new(_SECRET, payload.encode(), hashlib.sha256).hexdigest()[:32]


def generate_unsubscribe_token(email: str) -> str:
    """Return a signed, URL-safe unsubscribe token for the given email."""
    ts = datetime.now(tz=timezone.utc).isoformat()
    email_b64 = _b64_encode(email)
    ts_b64 = _b64_encode(ts)
    payload = f"{email_b64}.{ts_b64}"
    sig = _sign(payload)
    return f"{payload}.{sig}"


_TOKEN_MAX_AGE_DAYS = 30


def verify_unsubscribe_token(token: str) -> str | None:
    """Verify token signature and expiry; return embedded email or None if invalid."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    email_b64, ts_b64, sig = parts
    payload = f"{email_b64}.{ts_b64}"
    expected = _sign(payload)
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        ts_str = _b64_decode(ts_b64)
        issued = datetime.fromisoformat(ts_str)
        age = datetime.now(tz=timezone.utc) - issued
        if age.days > _TOKEN_MAX_AGE_DAYS:
            return None
        return _b64_decode(email_b64)
    except Exception:
        return None


# ── Digest payload builder (W14.6 / W14.7) ────────────────────────────────────

def render_digest_email(
    email: str,
    changes: list[dict[str, Any]],
    unsubscribe_token: str,
) -> str:
    """Return an HTML email body for a signal-change digest."""
    rows_html = "\n".join(
        f"<tr>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #e5e7eb;font-weight:600'>{c['ticker']}</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #e5e7eb;color:#6b7280'>{c.get('old_direction','—')}</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #e5e7eb;color:#1d4ed8'>{c.get('new_direction','—')}</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #e5e7eb'>{int(c.get('conviction', 0) * 100)}%</td>"
        f"</tr>"
        for c in changes
    )
    unsubscribe_url = f"/api/v1/notifications/unsubscribe?token={unsubscribe_token}"
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Signal Digest</title></head>
<body style="font-family:sans-serif;background:#f9fafb;padding:32px">
  <div style="max-width:600px;margin:0 auto;background:#fff;border-radius:8px;padding:32px;border:1px solid #e5e7eb">
    <h1 style="font-size:20px;color:#111827;margin-bottom:4px">Signal Changes</h1>
    <p style="color:#6b7280;font-size:14px;margin-bottom:24px">
      Your AI Quant Terminal has detected signal changes on your watchlist.
    </p>
    <table style="width:100%;border-collapse:collapse">
      <thead>
        <tr style="background:#f3f4f6">
          <th style="padding:8px 12px;text-align:left;font-size:12px;color:#6b7280;text-transform:uppercase">Ticker</th>
          <th style="padding:8px 12px;text-align:left;font-size:12px;color:#6b7280;text-transform:uppercase">Previous</th>
          <th style="padding:8px 12px;text-align:left;font-size:12px;color:#6b7280;text-transform:uppercase">New</th>
          <th style="padding:8px 12px;text-align:left;font-size:12px;color:#6b7280;text-transform:uppercase">Conviction</th>
        </tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
    <hr style="margin:24px 0;border:none;border-top:1px solid #e5e7eb">
    <p style="font-size:12px;color:#9ca3af;text-align:center">
      AI Quant Research Terminal · 123 Finance Street, New York, NY 10001<br>
      <a href="{unsubscribe_url}" style="color:#6b7280">Unsubscribe</a>
    </p>
  </div>
</body>
</html>"""


def build_digest_payload(
    email: str,
    changes: list[dict[str, Any]],
    unsubscribe_token: str,
) -> dict[str, Any]:
    """Return a Resend-compatible email payload dict with required headers."""
    html = render_digest_email(email, changes, unsubscribe_token)
    unsubscribe_url = f"/api/v1/notifications/unsubscribe?token={unsubscribe_token}"
    return {
        "from": "AI Quant Terminal <digest@ai-quant-terminal.com>",
        "to": [email],
        "subject": f"Signal Update — {len(changes)} change{'s' if len(changes) != 1 else ''}",
        "html": html,
        "headers": {
            "List-Unsubscribe": f"<{unsubscribe_url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    }


# ── Nightly digest job (W14.7) ─────────────────────────────────────────────────

async def daily_digest_job() -> None:
    """Query watchlist for signal changes in last 24h and send digest emails."""
    import os as _os
    resend_key = _os.getenv("RESEND_API_KEY", "").strip()
    if not resend_key:
        return

    import asyncio
    from src.db.notification_repo import get_preferences
    from src.db.watchlist_repo import list_watchlist
    from src.db.signal_repo import get_last_two_signals_sync

    prefs = await asyncio.to_thread(get_preferences)
    if not prefs or not prefs.get("email_enabled"):
        return

    email = prefs["email_address"]
    min_conviction = prefs.get("min_conviction_for_alert", 0.6)
    watchlist = await asyncio.to_thread(list_watchlist)

    changes: list[dict[str, Any]] = []
    for item in watchlist:
        ticker = item["ticker"]
        signals = await asyncio.to_thread(get_last_two_signals_sync, ticker, 2)
        if not signals:
            continue
        current = signals[0]
        previous = signals[1] if len(signals) > 1 else None
        if current.conviction < min_conviction:
            continue
        # Only include if direction changed (or no previous signal exists)
        if previous is not None and current.direction == previous.direction:
            continue
        changes.append({
            "ticker": ticker,
            "old_direction": previous.direction if previous else None,
            "new_direction": current.direction,
            "conviction": current.conviction,
            "signal_id": current.id,
        })

    if not changes:
        return

    token = generate_unsubscribe_token(email)
    payload = build_digest_payload(email, changes, token)

    import resend  # type: ignore[import]
    resend.api_key = resend_key
    try:
        await asyncio.to_thread(resend.Emails.send, payload)
    except Exception as exc:
        from loguru import logger as _log
        _log.error(f"daily_digest_job: Resend send failed: {exc}")
