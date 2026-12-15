from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class IndustryUpdateRequest(BaseModel):
    industry_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    industry_type: Optional[str] = Field(default=None, max_length=120)
    contact_person: Optional[str] = Field(default=None, max_length=150)
    email: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=200)
    district: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    required_residue_types: Optional[list[str]] = None
    required_quantity_tonnes: Optional[float] = Field(default=None, ge=0)
    quality_requirements: Optional[str] = None
    max_moisture_percent: Optional[float] = Field(default=None, ge=0, le=100)
    preferred_collection_location: Optional[str] = Field(default=None, max_length=200)


class IndustryResponse(BaseModel):
    id: int
    user_id: int
    industry_name: str
    industry_type: str
    contact_person: str
    phone: str
    email: Optional[str] = None
    location: str
    district: str
    state: str
    required_residue_types: list[str]
    required_quantity_tonnes: Optional[float] = None
    quality_requirements: Optional[str] = None
    max_moisture_percent: Optional[float] = None
    preferred_collection_location: Optional[str] = None
    is_verified: bool
    created_at: datetime


class IndustryRequirementCreate(BaseModel):
    residue_type_id: int
    required_quantity_tonnes: float = Field(..., gt=0)
    max_price_per_tonne: Optional[float] = Field(default=None, gt=0)
    max_moisture_percent: Optional[float] = Field(default=None, ge=0, le=100)
    preferred_quality_grade: Optional[str] = None
    delivery_location: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = None


class IndustryRequirementResponse(BaseModel):
    id: int
    industry_id: int
    industry_name: Optional[str] = None
    residue_type_id: int
    residue_type_name: Optional[str] = None
    required_quantity_tonnes: float
    fulfilled_quantity_tonnes: float
    max_price_per_tonne: Optional[float] = None
    max_moisture_percent: Optional[float] = None
    preferred_quality_grade: Optional[str] = None
    delivery_location: str
    notes: Optional[str] = None
    status: str
    created_at: datetime
