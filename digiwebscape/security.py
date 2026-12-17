"""
DigiWebscape SDK — Webhook Security & Signature Verification
"""

import hmac
import hashlib
import time
from typing import List, Optional


def verify_webhook_signature(
    payload: str,
    signature_header: str,
    secret: str,
    tolerance_seconds: int = 300
) -> bool:
    """
    Verifies an inbound webhook HMAC-SHA256 signature conforming to the Standard Webhooks spec.
    Timing-safe and protects against replay attacks.
    """
    if not signature_header or not secret:
        return False

    timestamp: Optional[int] = None
    received_signatures: List[str] = []

    for part in (p.strip() for p in signature_header.split(",")):
        if part.startswith("t="):
            if not part[2:].isdigit():
                return False
            timestamp = int(part[2:])
        elif part.startswith("v1="):
            received_signatures.append(part[3:])

    if timestamp is None or not received_signatures:
        return False

    now = int(time.time())
    if abs(now - timestamp) > tolerance_seconds:
        return False

    # Strip whsec_ prefix if present
    clean_secret = secret[6:] if secret.startswith("whsec_") else secret
    signed_payload = f"{timestamp}.{payload}".encode("utf-8")
    secret_bytes = clean_secret.encode("utf-8")

    expected_signature = hmac.new(secret_bytes, signed_payload, hashlib.sha256).hexdigest()

    # Several v1 values are allowed so that a signing secret can be rotated without downtime.
    return any(hmac.compare_digest(expected_signature, received) for received in received_signatures)
