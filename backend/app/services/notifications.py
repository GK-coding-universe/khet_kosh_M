from typing import Optional

from sqlalchemy.orm import Session

from app.integrations.sms import send_sms
from app.models.notification import Notification


def create_notification(
    db: Session,
    *,
    event_type: str,
    title: str,
    message: str,
    user_id: Optional[int] = None,
    farmer_id: Optional[int] = None,
    channel: str = "dashboard",
    phone: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> Notification:
    """
    Persist a dashboard notification and optionally dispatch SMS/Voice/IVR
    if a provider is configured.
    """
    status = "sent" if channel == "dashboard" else "queued"
    provider_message_id = None
    extra = dict(metadata or {})

    if channel == "sms" and phone:
        res = send_sms(phone, message)
        status = res.status
        provider_message_id = res.provider_message_id
        extra["sms_provider"] = res.provider
        if res.detail:
            extra["provider_detail"] = res.detail
    elif channel in {"voice", "ivr"}:
        # Automated voice/IVR notifications depend on telephony provider credentials
        extra.setdefault("note", "Voice/IVR notifications dispatch through /api/calls telephony integration.")

    notif = Notification(
        user_id=user_id,
        farmer_id=farmer_id,
        channel=channel,
        event_type=event_type,
        title=title,
        message=message,
        status=status,
        provider_message_id=provider_message_id,
        is_read=False,
        metadata_json=extra,
    )
    db.add(notif)
    db.flush()
    return notif


def notify_user_and_sms(
    db: Session,
    *,
    event_type: str,
    title: str,
    message: str,
    user_id: Optional[int] = None,
    farmer_id: Optional[int] = None,
    phone: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> list[Notification]:
    created = [
        create_notification(
            db,
            event_type=event_type,
            title=title,
            message=message,
            user_id=user_id,
            farmer_id=farmer_id,
            channel="dashboard",
            metadata=metadata,
        )
    ]
    if phone:
        created.append(
            create_notification(
                db,
                event_type=event_type,
                title=title,
                message=message,
                user_id=user_id,
                farmer_id=farmer_id,
                channel="sms",
                phone=phone,
                metadata=metadata,
            )
        )
    return created
