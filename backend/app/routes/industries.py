import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.database import get_db
from app.models.marketplace import IndustryRequirement
from app.models.residue import ResidueType
from app.models.user import Industry, User, UserRole
from app.schemas.industry import (
    IndustryRequirementCreate,
    IndustryRequirementResponse,
    IndustryResponse,
    IndustryUpdateRequest,
)
from app.utils.geo import resolve_coordinates

router = APIRouter(prefix="/industries", tags=["Industries & Buyers"])


def _to_industry_response(ind: Industry) -> IndustryResponse:
    try:
        req_types = json.loads(ind.required_residue_types or "[]")
        if not isinstance(req_types, list):
            req_types = []
    except json.JSONDecodeError:
        req_types = []

    return IndustryResponse(
        id=ind.id,
        user_id=ind.user_id,
        industry_name=ind.industry_name,
        industry_type=ind.industry_type,
        contact_person=ind.contact_person,
        phone=ind.phone,
        email=ind.email,
        location=ind.location,
        district=ind.district,
        state=ind.state,
        required_residue_types=req_types,
        required_quantity_tonnes=ind.required_quantity_tonnes,
        quality_requirements=ind.quality_requirements,
        max_moisture_percent=ind.max_moisture_percent,
        preferred_collection_location=ind.preferred_collection_location,
        is_verified=ind.is_verified,
        created_at=ind.created_at,
    )


def _to_requirement_response(req: IndustryRequirement) -> IndustryRequirementResponse:
    return IndustryRequirementResponse(
        id=req.id,
        industry_id=req.industry_id,
        industry_name=req.industry.industry_name if req.industry else None,
        residue_type_id=req.residue_type_id,
        residue_type_name=req.residue_type.name if req.residue_type else None,
        required_quantity_tonnes=req.required_quantity_tonnes,
        fulfilled_quantity_tonnes=req.fulfilled_quantity_tonnes,
        max_price_per_tonne=req.max_price_per_tonne,
        max_moisture_percent=req.max_moisture_percent,
        preferred_quality_grade=req.preferred_quality_grade,
        delivery_location=req.delivery_location,
        notes=req.notes,
        status=req.status,
        created_at=req.created_at,
    )


@router.get("/me", response_model=IndustryResponse)
def get_my_industry_profile(current_user: User = Depends(require_roles(UserRole.INDUSTRY.value))):
    if not current_user.industry_profile:
        raise HTTPException(status_code=404, detail="Industry profile not found.")
    return _to_industry_response(current_user.industry_profile)


@router.patch("/me", response_model=IndustryResponse)
def update_my_industry_profile(
    payload: IndustryUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INDUSTRY.value)),
):
    ind = current_user.industry_profile
    if not ind:
        raise HTTPException(status_code=404, detail="Industry profile not found.")

    data = payload.model_dump(exclude_unset=True)
    if "required_residue_types" in data and data["required_residue_types"] is not None:
        ind.required_residue_types = json.dumps(data.pop("required_residue_types"))

    for field, value in data.items():
        setattr(ind, field, value)

    if payload.location or payload.district:
        lat, lon = resolve_coordinates(ind.latitude, ind.longitude, ind.district, ind.location)
        ind.latitude, ind.longitude = lat, lon

    db.commit()
    db.refresh(ind)
    return _to_industry_response(ind)


@router.get("", response_model=list[IndustryResponse])
def list_industries(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.AGENT.value, UserRole.INDUSTRY.value)),
):
    if current_user.role == UserRole.INDUSTRY.value:
        return [_to_industry_response(current_user.industry_profile)] if current_user.industry_profile else []
    industries = db.query(Industry).order_by(Industry.id.desc()).all()
    return [_to_industry_response(i) for i in industries]


@router.post("/requirements", response_model=IndustryRequirementResponse, status_code=status.HTTP_201_CREATED)
def create_purchase_requirement(
    payload: IndustryRequirementCreate,
    industry_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INDUSTRY.value, UserRole.ADMIN.value)),
):
    if current_user.role == UserRole.INDUSTRY.value:
        ind = current_user.industry_profile
    else:
        ind = db.query(Industry).filter(Industry.id == industry_id).first() if industry_id else None
    if not ind:
        raise HTTPException(status_code=404, detail="Industry profile not found.")

    rt = db.query(ResidueType).filter(ResidueType.id == payload.residue_type_id).first()
    if not rt:
        raise HTTPException(status_code=404, detail="Residue type not found.")

    delivery_loc = payload.delivery_location or ind.preferred_collection_location or ind.location
    lat, lon = resolve_coordinates(ind.latitude, ind.longitude, ind.district, delivery_loc)

    req = IndustryRequirement(
        industry_id=ind.id,
        residue_type_id=rt.id,
        required_quantity_tonnes=payload.required_quantity_tonnes,
        max_price_per_tonne=payload.max_price_per_tonne,
        max_moisture_percent=payload.max_moisture_percent,
        preferred_quality_grade=payload.preferred_quality_grade,
        delivery_location=delivery_loc,
        latitude=lat,
        longitude=lon,
        notes=payload.notes,
        status="open",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return _to_requirement_response(req)


@router.get("/requirements", response_model=list[IndustryRequirementResponse])
def list_purchase_requirements(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = db.query(IndustryRequirement)
    if current_user.role == UserRole.INDUSTRY.value and current_user.industry_profile:
        query = query.filter(IndustryRequirement.industry_id == current_user.industry_profile.id)
    elif current_user.role == UserRole.FARMER.value:
        query = query.filter(IndustryRequirement.status.in_(["open", "partially_matched"]))
    if status_filter:
        query = query.filter(IndustryRequirement.status == status_filter)
    reqs = query.order_by(IndustryRequirement.id.desc()).limit(100).all()
    return [_to_requirement_response(r) for r in reqs]
