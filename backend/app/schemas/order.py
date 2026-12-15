from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

OrderStatusLiteral = Literal[
    "requested",
    "pending_verification",
    "accepted",
    "pickup_scheduled",
    "in_transit",
    "delivered",
    "completed",
    "cancelled",
]


class OrderItemRequest(BaseModel):
    listing_id: int
    quantity_tonnes: float = Field(..., gt=0)
    agreed_rate_per_tonne: Optional[float] = Field(default=None, gt=0)


class OrderCreateRequest(BaseModel):
    buyer_id: Optional[int] = None  # Admin can create on behalf of a buyer; industry uses own profile
    requirement_id: Optional[int] = None
    items: list[OrderItemRequest] = Field(..., min_length=1)
    delivery_location: Optional[str] = Field(default=None, max_length=255)
    delivery_notes: Optional[str] = None


class OrderStatusUpdateRequest(BaseModel):
    status: OrderStatusLiteral
    note: Optional[str] = None


class OrderItemResponse(BaseModel):
    id: int
    listing_id: int
    farmer_id: int
    farmer_name: Optional[str] = None
    village: Optional[str] = None
    quantity_tonnes: float
    agreed_rate_per_tonne: float
    gross_amount: float
    transport_share: float
    commission_share: float
    handling_share: float
    net_farmer_amount: float


class OrderResponse(BaseModel):
    id: int
    order_code: str
    buyer_id: int
    buyer_name: Optional[str] = None
    requirement_id: Optional[int] = None
    residue_type_id: int
    residue_type_name: Optional[str] = None
    is_collective: bool
    total_quantity_tonnes: float
    agreed_price_per_tonne: float
    subtotal_amount: float
    transportation_cost: float
    service_commission: float
    handling_charges: float
    total_buyer_amount: float
    net_farmer_payout: float
    status: str
    delivery_location: str
    delivery_notes: Optional[str] = None
    payment_status: str
    status_history: list[dict[str, Any]]
    ordered_at: datetime
    items: list[OrderItemResponse]
