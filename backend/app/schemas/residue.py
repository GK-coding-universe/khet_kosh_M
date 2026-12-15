from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ResidueTypeResponse(BaseModel):
    id: int
    name: str
    category: str
    emoji: str
    accent_color: str
    base_price_per_tonne: float
    default_moisture_percent: float
    common_uses: str

    model_config = {"from_attributes": True}


class PriceEstimateRequest(BaseModel):
    residue_type_id: Optional[int] = None
    residue_name: Optional[str] = None
    quantity: float = Field(..., gt=0)
    unit: Literal["tonnes", "kg"] = "tonnes"
    quality_grade: Literal["premium", "standard", "basic"] = "standard"
    moisture_percent: Optional[float] = Field(default=None, ge=0, le=100)
    district: Optional[str] = None
    distance_km: Optional[float] = Field(default=None, ge=0)


class PriceEstimateResponse(BaseModel):
    residue_name: str
    quantity_tonnes: float
    base_rate_per_tonne: float
    effective_rate_per_tonne: float
    gross_value: float
    distance_km: float
    transport_cost: float
    service_commission: float
    handling_charges: float
    net_farmer_payout: float
    rules_applied: dict[str, Any]


class ResidueListingCreate(BaseModel):
    farmer_id: Optional[int] = None  # Required when Agent/Admin creates on behalf of a farmer
    residue_type_id: int
    total_quantity: float = Field(..., gt=0)
    quantity_unit: Literal["tonnes", "kg"] = "tonnes"
    moisture_percent: float = Field(default=14.0, ge=0, le=95)
    quality_grade: Literal["premium", "standard", "basic"] = "standard"
    quality_notes: Optional[str] = None
    harvest_date: Optional[date] = None
    storage_condition: str = Field(default="Covered stack", max_length=120)
    village: Optional[str] = Field(default=None, max_length=120)
    district: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    pickup_location: Optional[str] = Field(default=None, max_length=255)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    image_urls: list[str] = Field(default_factory=list)
    ai_identified_type: Optional[str] = None
    ai_confidence: Optional[float] = None


class ResidueListingUpdate(BaseModel):
    total_quantity: Optional[float] = Field(default=None, gt=0)
    available_quantity: Optional[float] = Field(default=None, ge=0)
    moisture_percent: Optional[float] = Field(default=None, ge=0, le=95)
    quality_grade: Optional[Literal["premium", "standard", "basic"]] = None
    quality_notes: Optional[str] = None
    harvest_date: Optional[date] = None
    storage_condition: Optional[str] = Field(default=None, max_length=120)
    pickup_location: Optional[str] = Field(default=None, max_length=255)
    availability_status: Optional[Literal["available", "limited", "reserved", "sold_out", "draft"]] = None
    image_urls: Optional[list[str]] = None


class ResidueVerifyRequest(BaseModel):
    verification_status: Literal["verified", "rejected", "pending_verification"]
    quality_grade: Optional[Literal["premium", "standard", "basic"]] = None
    moisture_percent: Optional[float] = Field(default=None, ge=0, le=95)
    verification_notes: Optional[str] = None


class ResidueListingResponse(BaseModel):
    id: int
    listing_code: str
    farmer_id: int
    farmer_name: Optional[str] = None
    farmer_pass_id: Optional[str] = None
    residue_type_id: int
    residue_type_name: str
    residue_category: str
    residue_emoji: str
    accent_color: str
    source_channel: str
    total_quantity: float
    available_quantity: float
    quantity_unit: str
    moisture_percent: float
    quality_grade: str
    quality_notes: Optional[str] = None
    harvest_date: Optional[date] = None
    storage_condition: str
    village: str
    district: str
    state: str
    pickup_location: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    image_urls: list[str]
    ai_identified_type: Optional[str] = None
    ai_confidence: Optional[float] = None
    availability_status: str
    estimated_price_per_tonne: float
    estimated_total_price: float
    verification_status: str
    verified_at: Optional[datetime] = None
    verification_notes: Optional[str] = None
    created_at: datetime
