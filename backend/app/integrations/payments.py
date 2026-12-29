"""Payment webhook verification helpers for Razorpay and Stripe (feature-flagged OFF by default)."""
from __future__ import annotations

import hashlib
import hmac
import time


def verify_razorpay_signature(*, secret: str, raw_body: bytes, signature: str | None) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_stripe_signature(
    *,
    secret: str,
    raw_body: bytes,
    stripe_signature: str | None,
    tolerance_seconds: int = 300,
) -> bool:
    if not secret or not stripe_signature:
        return False
    parts: dict[str, str] = {}
    for item in stripe_signature.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()
    ts = parts.get("t")
    sig = parts.get("v1")
    if not ts or not sig:
        return False
    try:
        if abs(int(time.time()) - int(ts)) > tolerance_seconds:
            return False
    except ValueError:
        return False
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)
