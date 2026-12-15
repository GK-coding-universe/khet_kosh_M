from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user
from app.database import get_db
from app.models.marketplace import IndustryRequirement
from app.models.user import User, UserRole
from app.schemas.marketplace import MatchQueryRequest
from app.services.matching import find_marketplace_matches
from app.utils.geo import resolve_coordinates

router = APIRouter(prefix="/marketplace", tags=["Marketplace & Matching"])


@router.post("/match")
def match_residues(
    payload: MatchQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    industry = current_user.industry_profile if current_user.role == UserRole.INDUSTRY.value else None
    lat, lon = resolve_coordinates(None, None, payload.buyer_district, payload.buyer_district)
    return find_marketplace_matches(
        db,
        residue_type_id=payload.residue_type_id,
        residue_category=payload.residue_category,
        required_quantity_tonnes=payload.required_quantity_tonnes,
        max_moisture_percent=payload.max_moisture_percent,
        min_quality_grade=payload.min_quality_grade,
        max_price_per_tonne=payload.max_price_per_tonne,
        buyer_lat=lat,
        buyer_lon=lon,
        buyer_district=payload.buyer_district,
        industry=industry,
        max_distance_km=payload.max_distance_km,
    )


@router.get("/requirements/{requirement_id}/matches")
def match_for_requirement(
    requirement_id: int,
    max_distance_km: float = Query(default=600.0, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    req = db.query(IndustryRequirement).filter(IndustryRequirement.id == requirement_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Industry requirement not found.")

    if current_user.role == UserRole.INDUSTRY.value and (
        not current_user.industry_profile or req.industry_id != current_user.industry_profile.id
    ):
        raise HTTPException(status_code=403, detail="Cannot access matches for another industry's requirement.")

    remaining_qty = max(1.0, req.required_quantity_tonnes - req.fulfilled_quantity_tonnes)
    return find_marketplace_matches(
        db,
        residue_type_id=req.residue_type_id,
        required_quantity_tonnes=remaining_qty,
        max_moisture_percent=req.max_moisture_percent,
        min_quality_grade=req.preferred_quality_grade,
        max_price_per_tonne=req.max_price_per_tonne,
        buyer_lat=req.latitude,
        buyer_lon=req.longitude,
        buyer_district=req.industry.district if req.industry else None,
        industry=req.industry,
        max_distance_km=max_distance_km,
    )


@router.get("/open-demand")
def get_open_demand(db: Session = Depends(get_db)):
    """Public open industry purchase requirements for the marketplace."""
    reqs = (
        db.query(IndustryRequirement)
        .filter(IndustryRequirement.status.in_(["open", "partially_matched"]))
        .order_by(IndustryRequirement.id.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "industry_id": r.industry_id,
            "industry_name": r.industry.industry_name if r.industry else "Industry Buyer",
            "residue_type_id": r.residue_type_id,
            "residue_type_name": r.residue_type.name if r.residue_type else "Residue",
            "residue_emoji": r.residue_type.emoji if r.residue_type else "🌾",
            "required_quantity_tonnes": r.required_quantity_tonnes,
            "fulfilled_quantity_tonnes": r.fulfilled_quantity_tonnes,
            "max_price_per_tonne": r.max_price_per_tonne,
            "max_moisture_percent": r.max_moisture_percent,
            "delivery_location": r.delivery_location,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in reqs
    ]
