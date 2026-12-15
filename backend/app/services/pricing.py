from dataclasses import dataclass
from typing import Optional

from app.config import get_settings

QUALITY_MULTIPLIERS = {
    "premium": 1.10,
    "standard": 1.00,
    "basic": 0.85,
}


@dataclass
class PriceBreakdown:
    quantity_tonnes: float
    base_rate_per_tonne: float
    effective_rate_per_tonne: float
    gross_value: float
    distance_km: float
    transport_cost: float
    service_commission: float
    handling_charges: float
    net_farmer_payout: float
    rules_applied: dict


def to_tonnes(quantity: float, unit: str) -> float:
    if (unit or "tonnes").lower() in {"kg", "kilogram", "kilograms"}:
        return round(quantity / 1000.0, 4)
    return round(quantity, 4)


def calculate_transparent_pricing(
    *,
    base_price_per_tonne: float,
    quantity: float,
    unit: str = "tonnes",
    quality_grade: str = "standard",
    moisture_percent: Optional[float] = None,
    distance_km: Optional[float] = None,
) -> PriceBreakdown:
    settings = get_settings()
    tonnes = to_tonnes(quantity, unit)
    grade = (quality_grade or "standard").lower()
    quality_mult = QUALITY_MULTIPLIERS.get(grade, 1.0)

    # Moisture penalty/bonus: excess moisture > 20% reduces effective rate up to 15%
    moisture_mult = 1.0
    if moisture_percent is not None:
        if moisture_percent <= 12:
            moisture_mult = 1.03
        elif moisture_percent > 20:
            excess = min(moisture_percent - 20.0, 30.0)
            moisture_mult = max(0.85, 1.0 - (excess * 0.005))

    effective_rate = round(base_price_per_tonne * quality_mult * moisture_mult, 2)
    gross = round(tonnes * effective_rate, 2)

    dist = distance_km if distance_km is not None else settings.DEFAULT_DISTANCE_KM
    transport = round(
        (tonnes * dist * settings.TRANSPORT_RATE_PER_TONNE_KM)
        + (tonnes * settings.TRANSPORT_BASE_FEE_PER_TONNE),
        2,
    )
    commission = round(gross * settings.COMMISSION_RATE, 2)
    handling = round(gross * settings.HANDLING_RATE, 2)
    net_payout = round(max(0.0, gross - transport - commission - handling), 2)

    return PriceBreakdown(
        quantity_tonnes=tonnes,
        base_rate_per_tonne=round(base_price_per_tonne, 2),
        effective_rate_per_tonne=effective_rate,
        gross_value=gross,
        distance_km=round(dist, 2),
        transport_cost=transport,
        service_commission=commission,
        handling_charges=handling,
        net_farmer_payout=net_payout,
        rules_applied={
            "quality_multiplier": quality_mult,
            "moisture_multiplier": round(moisture_mult, 4),
            "commission_rate": settings.COMMISSION_RATE,
            "handling_rate": settings.HANDLING_RATE,
            "transport_rate_per_tonne_km": settings.TRANSPORT_RATE_PER_TONNE_KM,
            "transport_base_fee_per_tonne": settings.TRANSPORT_BASE_FEE_PER_TONNE,
        },
    )
