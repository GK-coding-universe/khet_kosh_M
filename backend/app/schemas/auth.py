from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.utils.phone import normalize_phone

AllowedRegisterRole = Literal["farmer", "industry", "agent", "admin"]


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str = Field(..., min_length=10, max_length=20)
    email: Optional[EmailStr] = None
    password: str = Field(..., min_length=6, max_length=128)
    role: AllowedRegisterRole = "farmer"
    preferred_language: str = Field(default="en", max_length=20)

    # Optional farmer-specific registration fields
    state: Optional[str] = Field(default="Maharashtra", max_length=100)
    district: Optional[str] = Field(default="", max_length=100)
    village: Optional[str] = Field(default="", max_length=120)
    farm_location: Optional[str] = Field(default="", max_length=255)
    approximate_land_area_acres: Optional[float] = Field(default=None, ge=0)
    fpo_or_cooperative: Optional[str] = Field(default=None, max_length=150)
    has_smartphone: bool = True

    # Optional industry-specific registration fields
    industry_name: Optional[str] = Field(default=None, max_length=200)
    industry_type: Optional[str] = Field(default="Bioenergy / Biomass", max_length=120)
    industry_location: Optional[str] = Field(default=None, max_length=200)

    # Optional agent-specific registration fields
    assigned_villages: Optional[str] = Field(default="", max_length=500)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_phone(v)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255, description="Phone number or email")
    password: str = Field(..., min_length=1, max_length=128)


class UserProfileResponse(BaseModel):
    id: int
    full_name: str
    email: Optional[str] = None
    phone: str
    role: str
    preferred_language: str
    is_active: bool
    phone_verified: bool
    created_at: datetime
    farmer_id: Optional[int] = None
    farmer_pass_id: Optional[str] = None
    agent_id: Optional[int] = None
    industry_id: Optional[int] = None

    model_config = {"from_attributes": True}


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class UpdateUserMeRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    preferred_language: Optional[str] = Field(default=None, max_length=20)


class RequestOtpPayload(BaseModel):
    phone: Optional[str] = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_phone(v) if v else None


class VerifyOtpPayload(BaseModel):
    phone: Optional[str] = None
    otp: str = Field(..., min_length=6, max_length=6)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_phone(v) if v else None


class PasswordResetRequestPayload(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)


class PasswordResetConfirmPayload(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)
    reset_token: str = Field(..., min_length=4, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)
