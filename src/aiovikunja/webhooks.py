"""Webhooks of Vikunja."""

from __future__ import annotations

import hashlib
import hmac

SIGNATURE_HEADER = "X-Vikunja-Signature"


def verify_webhook_signature(secret: str, body: bytes, signature: str) -> bool:
    """Return True if the signature of a webhook request matches its body.

    Vikunja signs the body with HMAC-SHA256 and sends the hex digest in the
    X-Vikunja-Signature header.
    """
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
