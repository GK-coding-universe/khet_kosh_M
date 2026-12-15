from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class FarmerPassResponse(BaseModel):
    pass_id: str
    farmer_id: int
    farmer_name: str
    phone: str
    village: str
    district: str
    state: str
    preferred_language: str
    fpo_or_cooperative: Optional[str] = None
    verification_status: str
    registration_status: str
    issued_at: datetime
    qr_payload: str
    qr_image_data_url: str
    residue_listings: list[dict[str, Any]]
    order_history: list[dict[str, Any]]
    transaction_history: list[dict[str, Any]]
    collection_status_summary: list[dict[str, Any]]
