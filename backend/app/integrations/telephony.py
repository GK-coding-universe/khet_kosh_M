from dataclasses import dataclass
from typing import Optional
from xml.sax.saxutils import escape

import httpx

from app.config import get_settings


@dataclass
class OutboundCallResult:
    provider: str
    configured: bool
    dispatched: bool
    provider_call_sid: Optional[str] = None
    call_status: str = "provider_not_configured"
    detail: Optional[str] = None


def telephony_status() -> dict:
    settings = get_settings()
    provider = (settings.TELEPHONY_PROVIDER or "none").lower()
    twilio_ok = bool(
        settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_PHONE_NUMBER
    )
    exotel_ok = bool(
        settings.EXOTEL_API_KEY and settings.EXOTEL_API_TOKEN and settings.EXOTEL_SID and settings.EXOTEL_CALLER_ID
    )
    configured = (provider == "twilio" and twilio_ok) or (provider == "exotel" and exotel_ok)
    return {
        "provider": provider,
        "configured": configured,
        "helpline_number": settings.KHETKOSH_HELPLINE_NUMBER,
        "required_env_vars": (
            ["TELEPHONY_PROVIDER=twilio", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER"]
            if provider in {"none", "twilio"}
            else ["TELEPHONY_PROVIDER=exotel", "EXOTEL_API_KEY", "EXOTEL_API_TOKEN", "EXOTEL_SID", "EXOTEL_CALLER_ID"]
        ),
    }


def initiate_outbound_call(*, to_phone: str, call_code: str, webhook_url: str) -> OutboundCallResult:
    """
    Initiate a real outbound voice call through Twilio or Exotel.
    Honest behavior: never claims a call is ringing if credentials are missing.
    """
    settings = get_settings()
    provider = (settings.TELEPHONY_PROVIDER or "none").lower()
    to_e164 = to_phone if to_phone.startswith("+") else f"+91{to_phone}"

    if provider == "twilio":
        if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_PHONE_NUMBER):
            return OutboundCallResult(
                provider="twilio",
                configured=False,
                dispatched=False,
                call_status="provider_not_configured",
                detail="Missing TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, or TWILIO_PHONE_NUMBER in .env.",
            )
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Calls.json"
        try:
            resp = httpx.post(
                url,
                data={
                    "To": to_e164,
                    "From": settings.TWILIO_PHONE_NUMBER,
                    "Url": webhook_url,
                    "StatusCallback": f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/calls/webhooks/twilio/status",
                    "Record": "true",
                },
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                timeout=15.0,
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                return OutboundCallResult(
                    provider="twilio",
                    configured=True,
                    dispatched=True,
                    provider_call_sid=data.get("sid"),
                    call_status="queued",
                )
            return OutboundCallResult(
                provider="twilio",
                configured=True,
                dispatched=False,
                call_status="failed",
                detail=f"Twilio API error {resp.status_code}: {resp.text[:200]}",
            )
        except httpx.HTTPError as exc:
            return OutboundCallResult(
                provider="twilio",
                configured=True,
                dispatched=False,
                call_status="failed",
                detail=str(exc),
            )

    if provider == "exotel":
        if not (settings.EXOTEL_API_KEY and settings.EXOTEL_API_TOKEN and settings.EXOTEL_SID and settings.EXOTEL_CALLER_ID):
            return OutboundCallResult(
                provider="exotel",
                configured=False,
                dispatched=False,
                call_status="provider_not_configured",
                detail="Missing Exotel credentials in .env.",
            )
        url = f"https://api.exotel.com/v1/Accounts/{settings.EXOTEL_SID}/Calls/connect.json"
        try:
            resp = httpx.post(
                url,
                data={
                    "From": to_e164,
                    "CallerId": settings.EXOTEL_CALLER_ID,
                    "Url": webhook_url,
                    "CustomField": call_code,
                },
                auth=(settings.EXOTEL_API_KEY, settings.EXOTEL_API_TOKEN),
                timeout=15.0,
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                sid = data.get("Call", {}).get("Sid")
                return OutboundCallResult(
                    provider="exotel",
                    configured=True,
                    dispatched=True,
                    provider_call_sid=sid,
                    call_status="queued",
                )
            return OutboundCallResult(
                provider="exotel",
                configured=True,
                dispatched=False,
                call_status="failed",
                detail=f"Exotel API error {resp.status_code}: {resp.text[:200]}",
            )
        except httpx.HTTPError as exc:
            return OutboundCallResult(
                provider="exotel",
                configured=True,
                dispatched=False,
                call_status="failed",
                detail=str(exc),
            )

    return OutboundCallResult(
        provider="none",
        configured=False,
        dispatched=False,
        call_status="provider_not_configured",
        detail=(
            "TELEPHONY_PROVIDER is 'none'. Configure Twilio or Exotel credentials in backend/.env for real PSTN calls. "
            "You can still test the AI voice turn & extraction pipeline via /api/calls/{call_id}/turn."
        ),
    )


def build_twiml_gather(prompt_text: str, action_url: str, language: str = "hi") -> str:
    tw_lang = {"hi": "hi-IN", "mr": "mr-IN", "en": "en-IN"}.get((language or "hi")[:2], "hi-IN")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Gather input="speech dtmf" language="{tw_lang}" numDigits="1" timeout="6" action="{escape(action_url)}" method="POST">'
        f'<Say language="{tw_lang}">{escape(prompt_text)}</Say>'
        "</Gather>"
        f'<Say language="{tw_lang}">Thank you for calling KhetKosh.</Say>'
        "</Response>"
    )
