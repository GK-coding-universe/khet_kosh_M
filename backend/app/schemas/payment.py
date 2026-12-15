from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

PaymentStatusLiteral = Literal["pending", "processing", "successful", "failed", "refunded"]


class PaymentStatusUpdateRequest(BaseModel):
    payment_status: PaymentStatusLiteral
    payment_method: Optional[Literal["bank_transfer", "upi", "razorpay", "stripe", "escrow_pending"]] = None
    payment_reference: Optional[str] = Field(default=None, max_length=120)
    verified_confirmation: bool = False
    gateway_signature: Optional[str] = None
    gateway_order_id: Optional[str] = None
    notes: Optional[str] = None


class PaymentResponse(BaseModel):
    id: int
    transaction_code: str
    order_id: int
    order_code: Optional[str] = None
    farmer_id: int
    farmer_name: Optional[str] = None
    buyer_id: int
    buyer_name: Optional[str] = None
    total_amount: float
    agreed_rate: float
    payment_method: str
    payment_reference: Optional[str] = None
    gateway_provider: Optional[str] = None
    gateway_verified: bool
    transaction_date: datetime
    payment_status: str
    notes: Optional[str] = None
