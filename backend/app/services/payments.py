"""Provider-agnostic payment helpers.

This is a scaffolding stub that mimics a gateway (e.g. Stripe) without network calls.
In production, replace `create_intent` with a real gateway call and `verify_webhook`
with the gateway's signature verification (e.g. stripe.Webhook.construct_event).
"""

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass

from app.core.config import settings


@dataclass
class CreatedIntent:
    provider_ref: str
    client_secret: str


def create_intent(amount_cents: int, currency: str, metadata: dict) -> CreatedIntent:
    """Create a payment intent with the provider and return its reference + secret."""
    ref = f"pi_{secrets.token_hex(12)}"
    secret = f"{ref}_secret_{secrets.token_hex(8)}"
    return CreatedIntent(provider_ref=ref, client_secret=secret)


def sign_payload(raw_body: bytes) -> str:
    """Test/helper signer using the configured webhook secret (HMAC-SHA256)."""
    return hmac.new(
        settings.STRIPE_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()


def verify_webhook(raw_body: bytes, signature: str) -> dict:
    """Verify the webhook signature and return the parsed event.

    Raises ValueError if the signature is missing/invalid. If no webhook secret is
    configured (local/dev), verification is skipped but the body is still parsed.
    """
    secret = settings.STRIPE_WEBHOOK_SECRET
    if secret:
        if not signature:
            raise ValueError("Missing signature")
        expected = sign_payload(raw_body)
        if not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid signature")
    return json.loads(raw_body.decode("utf-8"))
