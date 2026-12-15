from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

CollectionStatusLiteral = Literal[
    "scheduled",
    "en_route",
    "partially_collected",
    "collected",
    "delivered",
    "cancelled",
]


class VehicleCreateRequest(BaseModel):
    registration_number: str = Field(..., min_length=4, max_length=40)
    vehicle_type: str = Field(..., min_length=2, max_length=60)
    capacity_tonnes: float = Field(..., gt=0)
    driver_name: str = Field(..., min_length=2, max_length=120)
    driver_phone: str = Field(..., min_length=10, max_length=20)
    base_location: str = Field(default="", max_length=150)


class VehicleResponse(BaseModel):
    id: int
    registration_number: str
    vehicle_type: str
    capacity_tonnes: float
    driver_name: str
    driver_phone: str
    base_location: str
    is_available: bool

    model_config = {"from_attributes": True}


class PickupCreateRequest(BaseModel):
    order_id: int
    vehicle_id: Optional[int] = None
    assigned_agent_id: Optional[int] = None
    collection_location: Optional[str] = Field(default=None, max_length=255)
    route_notes: Optional[str] = None
    scheduled_date: date
    scheduled_slot: Literal["Morning", "Afternoon", "Evening"] = "Morning"


class PickupStatusUpdateRequest(BaseModel):
    collection_status: CollectionStatusLiteral
    quantity_collected_tonnes: Optional[float] = Field(default=None, ge=0)
    vehicle_id: Optional[int] = None
    route_notes: Optional[str] = None


class PickupResponse(BaseModel):
    id: int
    pickup_code: str
    order_id: int
    order_code: Optional[str] = None
    vehicle_id: Optional[int] = None
    vehicle_registration: Optional[str] = None
    driver_name: Optional[str] = None
    driver_phone: Optional[str] = None
    assigned_agent_id: Optional[int] = None
    collection_location: str
    route_notes: Optional[str] = None
    is_collective_pickup: bool
    farmer_stops: list[dict[str, Any]]
    scheduled_date: date
    scheduled_slot: str
    collection_status: str
    quantity_collected_tonnes: float
    estimated_transport_cost: float
    collected_at: Optional[datetime] = None
    created_at: datetime
