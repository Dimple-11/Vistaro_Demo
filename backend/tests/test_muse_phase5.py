"""Phase 5 Muse unit tests: payment webhook HMAC verification & llms.txt builder."""
from __future__ import annotations

import hashlib
import hmac
import time

from app.api.muse_phase5 import build_llms_files
from app.integrations.payments import verify_razorpay_signature, verify_stripe_signature
from app.services.safe_fetch import ExtractedPage


def test_razorpay_signature_verification():
    body = b'{"event":"payment.captured"}'
    secret = "rzp_test_secret"
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_razorpay_signature(secret=secret, raw_body=body, signature=sig) is True
    assert verify_razorpay_signature(secret=secret, raw_body=body, signature="bad") is False


def test_stripe_signature_verification_and_replay_window():
    body = b'{"id":"evt_123"}'
    secret = "whsec_test"
    now = int(time.time())
    sig = hmac.new(secret.encode(), f"{now}.".encode() + body, hashlib.sha256).hexdigest()
    assert verify_stripe_signature(secret=secret, raw_body=body, stripe_signature=f"t={now},v1={sig}") is True
    old = now - 600
    old_sig = hmac.new(secret.encode(), f"{old}.".encode() + body, hashlib.sha256).hexdigest()
    assert verify_stripe_signature(secret=secret, raw_body=body, stripe_signature=f"t={old},v1={old_sig}") is False


def test_build_llms_files():
    page = ExtractedPage(
        url="https://example.com",
        status_code=200,
        title="Example Co",
        meta_description="Simple products for teams.",
        text="Example Co builds simple tools for small teams.",
    )
    out = build_llms_files("https://example.com", [page])
    assert "# Example Co" in out["llms_txt"]
    assert "Full Context" in out["llms_full_txt"]
    assert out["pages_scanned"] == 1
