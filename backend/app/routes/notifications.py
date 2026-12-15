from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.database import get_db
from app.models.notification import Notification
from app.models.user import Farmer, User, UserRole
from app.schemas.notification import NotificationCreateRequest, NotificationResponse
from app.services.notifications import create_notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationResponse])
def list_my_notifications(
    unread_only: bool = Query(default=False),
    channel: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = db.query(Notification)
    if current_user.role == UserRole.ADMIN.value:
        pass
    elif current_user.role == UserRole.FARMER.value and current_user.farmer_profile:
        query = query.filter(
            (Notification.user_id == current_user.id)
            | (Notification.farmer_id == current_user.farmer_profile.id)
        )
    else:
        query = query.filter(Notification.user_id == current_user.id)

    if unread_only:
        query = query.filter(Notification.is_read == False)  # noqa: E712
    if channel:
        query = query.filter(Notification.channel == channel)

    return query.order_by(Notification.id.desc()).limit(100).all()


@router.post("", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
def send_notification(
    payload: NotificationCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    phone = payload.phone
    user_id = payload.user_id
    if payload.farmer_id and not phone:
        farmer = db.query(Farmer).filter(Farmer.id == payload.farmer_id).first()
        if farmer:
            phone = farmer.phone
            user_id = user_id or farmer.user_id

    notif = create_notification(
        db,
        event_type=payload.event_type,
        title=payload.title,
        message=payload.message,
        user_id=user_id,
        farmer_id=payload.farmer_id,
        channel=payload.channel,
        phone=phone,
    )
    db.commit()
    db.refresh(notif)
    return notif


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")

    if current_user.role != UserRole.ADMIN.value and notif.user_id != current_user.id:
        if not (current_user.farmer_profile and notif.farmer_id == current_user.farmer_profile.id):
            raise HTTPException(status_code=403, detail="Forbidden.")

    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif
