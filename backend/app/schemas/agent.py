from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AgentUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    state: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    assigned_villages: Optional[str] = Field(default=None, max_length=500)


class AgentResponse(BaseModel):
    id: int
    user_id: int
    agent_code: str
    full_name: str
    phone: str
    state: str
    district: str
    assigned_villages: str
    is_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}
