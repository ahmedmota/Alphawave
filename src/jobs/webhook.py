"""
Webhook push with SSRF protection + HMAC signing — W14.1.

`is_safe_webhook_url(url)` validates HTTPS-only + blocks all private IP ranges.
`push_webhook(prefs, signal, previous)` sends a HMAC-SHA256 signed payload.
"""

import hashlib
import hmac
import ipaddress
import json
import socket
from typing import Any
from urllib.parse import urlparse

import httpx

from src.models.signal_schemas import SignalOutput

_WEBHOOK_TIMEOUT = 10.0
_MAX_RETRIES = 3


def is_safe_webhook_url(url: str) -> bool:
    """Return True only if the URL is safe to push a webhook to.

    Rules (all must pass):
    1. Scheme must be HTTPS.
    2. Hostname must resolve to a globally-routable IP.
       Blocked: RFC 1918, loopback, link-local (169.254.x.x / fe80::),
                multicast, reserved, unspecified.
    """
    try:
        parsed = urlparse(url)
    except Exception:
        return False

    if parsed.scheme != "https":
        return False

    hostname = parsed.hostname
    if not hostname:
        return False

    try:
        # Resolve to first available address (IPv4 or IPv6)
        info = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        if not info:
            return False
        resolved = info[0][4][0]
        ip = ipaddress.ip_address(resolved)
    except Exception:
        return False

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False

    return True


def _sign_body(body: str, secret: str) -> str:
    """Return sha256=<hex> HMAC signature for the given body."""
    sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"sha256={sig}"


async def push_webhook(
    prefs: dict[str, Any],
    signal: SignalOutput,
    previous: SignalOutput | None,
) -> dict[str, Any]:
    """Send a HMAC-SHA256 signed webhook notification for a signal change.

    Returns a dict with 'sent' bool, plus 'status_code' on success or
    'reason' on failure.
    """
    webhook_url = prefs.get("webhook_url") or ""
    webhook_secret = prefs.get("webhook_secret") or ""
    webhook_enabled = prefs.get("webhook_enabled", False)

    if not webhook_url or not webhook_enabled:
        return {"sent": False, "reason": "webhook not configured or disabled"}

    if not is_safe_webhook_url(webhook_url):
        return {"sent": False, "reason": "webhook URL blocked by SSRF protection"}

    payload = {
        "event": "signal.changed",
        "ticker": signal.ticker,
        "direction": signal.direction,
        "conviction": signal.conviction,
        "suggested_position_size": signal.suggested_position_size,
        "stop_loss_pct": signal.stop_loss_pct,
        "take_profit_pct": signal.take_profit_pct,
        "var_95_1d": signal.var_95_1d,
        "kelly_fraction": signal.kelly_fraction,
        "key_catalysts": signal.key_catalysts,
        "risk_flags": signal.risk_flags,
        "previous_direction": previous.direction if previous else None,
        "previous_conviction": previous.conviction if previous else None,
    }

    body = json.dumps(payload, separators=(",", ":"), default=str)
    signature = _sign_body(body, webhook_secret)

    headers = {
        "Content-Type": "application/json",
        "X-Signature-256": signature,
        "User-Agent": "AI-Quant-Terminal/1.0",
    }

    last_error: str = "unknown error"
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            async with httpx.AsyncClient(trust_env=False, timeout=_WEBHOOK_TIMEOUT) as client:
                resp = await client.post(webhook_url, content=body, headers=headers)
            return {"sent": True, "status_code": resp.status_code}
        except httpx.TimeoutException:
            last_error = f"timeout after {_WEBHOOK_TIMEOUT}s (attempt {attempt}/{_MAX_RETRIES})"
        except httpx.RequestError as exc:
            last_error = str(exc)
            break  # non-timeout network error — no point retrying

    return {"sent": False, "reason": last_error}
