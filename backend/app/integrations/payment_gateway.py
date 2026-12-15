import hashlib
import hmac
from typing import Optional

from app.config import get_settings


def verify_payment_confirmation(
    *,
    payment_reference: Optional[str],
    verified_confirmation: bool,
    gateway_signature: Optional[str] = None,
    gateway_order_id: Optional[str] = None,
) -> tuple[bool, str]:
    """
    Validate whether a payment has verified confirmation before marking it successful.
    Never marks a payment successful without explicit reference + confirmation
    (or cryptographic gateway signature when Razorpay/Stripe is configured).
    """
    settings = get_settings()
    gateway = (settings.PAYMENT_GATEWAY or "none").lower()

    if gateway == "razorpay" and settings.RAZORPAY_KEY_SECRET and gateway_signature and gateway_order_id and payment_reference:
        body = f"{gateway_order_id}|{payment_reference}".encode("utf-8")
        expected = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"), body, hashlib.sha256
        ).hexdigest()
        if hmac.compare_digest(expected, gateway_signature):
            return True, "razorpay_signature_verified"
        return False, "Invalid Razorpay signature."

    if not payment_reference or not payment_reference.strip():
        return False, "Payment reference (UTR / transaction reference) is required before confirming success."

    if not verified_confirmation:
        return False, "Verified payment confirmation flag is required before marking payment successful."

    return True, f"manual_verified_{gateway}"


def payment_gateway_status() -> dict:
    settings = get_settings()
    gateway = (settings.PAYMENT_GATEWAY or "none").lower()
    configured = (
        (gateway == "razorpay" and bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET))
        or (gateway == "stripe" and bool(settings.STRIPE_SECRET_KEY))
    )
    return {
        "gateway": gateway,
        "configured": configured,
        "mode": "live_gateway" if configured else "verified_manual_tracking",
    }
