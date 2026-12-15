from dataclasses import dataclass
from typing import Optional

import httpx

from app.config import get_settings


@dataclass
class SmsDispatchResult:
    delivered: bool
    status: str  # sent | provider_not_configured | failed
    provider: str
    provider_message_id: Optional[str] = None
    detail: Optional[str] = None


def send_sms(phone: str, message: str) -> SmsDispatchResult:
    """
    Send SMS via configured provider (Twilio or MSG91).
    Never fabricates delivery success when credentials are missing.
    """
    settings = get_settings()
    provider = (settings.SMS_PROVIDER or "none").lower()

    if provider == "twilio":
        if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_PHONE_NUMBER):
            return SmsDispatchResult(
                delivered=False,
                status="provider_not_configured",
                provider="twilio",
                detail="TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, or TWILIO_PHONE_NUMBER missing.",
            )
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        to_number = phone if phone.startswith("+") else f"+91{phone}"
        try:
            resp = httpx.post(
                url,
                data={"From": settings.TWILIO_PHONE_NUMBER, "To": to_number, "Body": message},
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                timeout=15.0,
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                return SmsDispatchResult(
                    delivered=True,
                    status="sent",
                    provider="twilio",
                    provider_message_id=data.get("sid"),
                )
            return SmsDispatchResult(
                delivered=False,
                status="failed",
                provider="twilio",
                detail=f"Twilio returned {resp.status_code}: {resp.text[:200]}",
            )
        except httpx.HTTPError as exc:
            return SmsDispatchResult(
                delivered=False,
                status="failed",
                provider="twilio",
                detail=str(exc),
            )

    if provider == "msg91":
        if not settings.MSG91_AUTH_KEY:
            return SmsDispatchResult(
                delivered=False,
                status="provider_not_configured",
                provider="msg91",
                detail="MSG91_AUTH_KEY missing.",
            )
        mobile = phone.lstrip("+")
        if len(mobile) == 10:
            mobile = f"91{mobile}"
        try:
            resp = httpx.post(
                "https://control.msg91.com/api/v5/flow/",
                headers={"authkey": settings.MSG91_AUTH_KEY, "Content-Type": "application/json"},
                json={
                    "template_id": settings.MSG91_TEMPLATE_ID,
                    "sender": settings.MSG91_SENDER_ID,
                    "mobiles": mobile,
                    "var1": message,
                },
                timeout=15.0,
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                return SmsDispatchResult(
                    delivered=True,
                    status="sent",
                    provider="msg91",
                    provider_message_id=data.get("request_id"),
                )
            return SmsDispatchResult(
                delivered=False,
                status="failed",
                provider="msg91",
                detail=f"MSG91 returned {resp.status_code}: {resp.text[:200]}",
            )
        except httpx.HTTPError as exc:
            return SmsDispatchResult(
                delivered=False,
                status="failed",
                provider="msg91",
                detail=str(exc),
            )

    return SmsDispatchResult(
        delivered=False,
        status="provider_not_configured",
        provider="none",
        detail="SMS_PROVIDER is set to 'none'. Configure Twilio or MSG91 in .env.",
    )
