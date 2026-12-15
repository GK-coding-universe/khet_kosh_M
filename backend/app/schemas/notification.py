from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class NotificationCreateRequest(BaseModel):
    user_id: Optional[int] = None
    farmer_id: Optional[int] = None
    channel: Literal["dashboard", "sms", "voice", "ivr"] = "dashboard"
    event_type: str = Field(default="manual_alert", max_length=60)
    title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=2)
    phone: Optional[str] = None


class NotificationResponse(BaseModel):
    id: int
    user_id: Optional[int] = None
    farmer_id: Optional[int] = None
    channel: str
    event_type: str
    title: str
    message: str
    status: str
    provider_message_id: Optional[str] = None
    is_read: bool
    metadata_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}
