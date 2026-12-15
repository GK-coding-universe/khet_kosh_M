from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.utils.phone import normalize_phone


class FarmerCreateByAgentRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str = Field(..., min_length=10, max_length=20)
    state: str = Field(..., min_length=2, max_length=100)
    district: str = Field(..., min_length=2, max_length=100)
    village: str = Field(..., min_length=2, max_length=120)
    preferred_language: str = Field(default="hi", max_length=20)
    farm_location: str = Field(default="", max_length=255)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    approximate_land_area_acres: Optional[float] = Field(default=None, ge=0)
    fpo_or_cooperative: Optional[str] = Field(default=None, max_length=150)
    has_smartphone: bool = False
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_phone(v)


class FarmerUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    state: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    village: Optional[str] = Field(default=None, max_length=120)
    preferred_language: Optional[str] = Field(default=None, max_length=20)
    farm_location: Optional[str] = Field(default=None, max_length=255)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    approximate_land_area_acres: Optional[float] = Field(default=None, ge=0)
    fpo_or_cooperative: Optional[str] = Field(default=None, max_length=150)
    has_smartphone: Optional[bool] = None


class FarmerVerifyRequest(BaseModel):
    verification_status: Literal["verified", "rejected", "pending"]


class FarmerResponse(BaseModel):
    id: int
    user_id: int
    registered_by_agent_id: Optional[int] = None
    full_name: str
    phone: str
    state: str
    district: str
    village: str
    preferred_language: str
    farm_location: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    approximate_land_area_acres: Optional[float] = None
    fpo_or_cooperative: Optional[str] = None
    has_smartphone: bool
    verification_status: str
    registration_date: datetime
    farmer_pass_id: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}
