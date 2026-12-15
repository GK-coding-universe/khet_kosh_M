from typing import Optional

from pydantic import BaseModel, Field


class MatchQueryRequest(BaseModel):
    residue_type_id: Optional[int] = None
    residue_category: Optional[str] = None
    required_quantity_tonnes: float = Field(default=10.0, gt=0)
    max_moisture_percent: Optional[float] = Field(default=None, ge=0, le=100)
    min_quality_grade: Optional[str] = None
    max_price_per_tonne: Optional[float] = Field(default=None, gt=0)
    buyer_district: Optional[str] = None
    max_distance_km: float = Field(default=600.0, gt=0)
