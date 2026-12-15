from typing import Any

from pydantic import BaseModel


class VillageAvailabilityRow(BaseModel):
    village: str
    district: str
    state: str
    listing_count: int
    available_tonnes: float


class AdminAnalyticsResponse(BaseModel):
    total_registered_farmers: int
    total_registered_industries: int
    total_registered_agents: int
    total_residue_listings: int
    pending_verification_listings: int
    total_available_residue_tonnes: float
    total_active_orders: int
    completed_orders: int
    pending_pickups: int
    completed_pickups: int
    pending_payments: int
    pending_payments_amount: float
    completed_transactions: int
    completed_transactions_amount: float
    total_ai_calls: int
    successful_calls: int
    failed_calls: int
    village_wise_residue_availability: list[VillageAvailabilityRow]
    integrations: dict[str, Any]
