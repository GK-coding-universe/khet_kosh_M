import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, hash_password, require_roles
from app.database import get_db
from app.models.user import Agent, Farmer, FarmerPass, User, UserRole
from app.schemas.farmer import (
    FarmerCreateByAgentRequest,
    FarmerResponse,
    FarmerUpdateRequest,
    FarmerVerifyRequest,
)
from app.services.farmer_pass import ensure_farmer_pass
from app.services.notifications import notify_user_and_sms
from app.utils.geo import resolve_coordinates

router = APIRouter(prefix="/farmers", tags=["Farmers"])


def _to_farmer_response(farmer: Farmer) -> FarmerResponse:
    return FarmerResponse(
        id=farmer.id,
        user_id=farmer.user_id,
        registered_by_agent_id=farmer.registered_by_agent_id,
        full_name=farmer.full_name,
        phone=farmer.phone,
        state=farmer.state,
        district=farmer.district,
        village=farmer.village,
        preferred_language=farmer.preferred_language,
        farm_location=farmer.farm_location,
        latitude=farmer.latitude,
        longitude=farmer.longitude,
        approximate_land_area_acres=farmer.approximate_land_area_acres,
        fpo_or_cooperative=farmer.fpo_or_cooperative,
        has_smartphone=farmer.has_smartphone,
        verification_status=farmer.verification_status,
        registration_date=farmer.registration_date,
        farmer_pass_id=farmer.farmer_pass.pass_id if farmer.farmer_pass else None,
        created_at=farmer.created_at,
    )


@router.post("/agent-register", response_model=FarmerResponse, status_code=status.HTTP_201_CREATED)
def register_farmer_by_agent(
    payload: FarmerCreateByAgentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    if db.query(User).filter(User.phone == payload.phone).first():
        raise HTTPException(status_code=409, detail="Phone number is already registered.")

    agent_id = current_user.agent_profile.id if current_user.agent_profile else None
    raw_password = payload.password or secrets.token_urlsafe(10)

    user = User(
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        password_hash=hash_password(raw_password),
        role=UserRole.FARMER.value,
        preferred_language=payload.preferred_language,
        is_active=True,
        phone_verified=True,  # Verified in-person by Village Agent / Admin
    )
    db.add(user)
    db.flush()

    lat, lon = resolve_coordinates(payload.latitude, payload.longitude, payload.district, payload.farm_location)
    farmer = Farmer(
        user_id=user.id,
        registered_by_agent_id=agent_id,
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        state=payload.state.strip(),
        district=payload.district.strip(),
        village=payload.village.strip(),
        preferred_language=payload.preferred_language,
        farm_location=payload.farm_location.strip() or f"{payload.village}, {payload.district}",
        latitude=lat,
        longitude=lon,
        approximate_land_area_acres=payload.approximate_land_area_acres,
        fpo_or_cooperative=payload.fpo_or_cooperative,
        has_smartphone=payload.has_smartphone,
        verification_status="verified",
        verified_by_user_id=current_user.id,
    )
    db.add(farmer)
    db.flush()

    fp = ensure_farmer_pass(db, farmer, status="active")
    notify_user_and_sms(
        db,
        event_type="farmer_registered_by_agent",
        title="Farmer Pass Issued",
        message=f"Namaste {farmer.full_name}, you are registered on KhetKosh. Your Farmer Pass ID is {fp.pass_id}.",
        user_id=user.id,
        farmer_id=farmer.id,
        phone=farmer.phone,
        metadata={"pass_id": fp.pass_id, "registered_by_user_id": current_user.id},
    )
    db.commit()
    db.refresh(farmer)
    return _to_farmer_response(farmer)


@router.get("/me", response_model=FarmerResponse)
def get_my_farmer_profile(
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
):
    if not current_user.farmer_profile:
        raise HTTPException(status_code=404, detail="Farmer profile not found.")
    return _to_farmer_response(current_user.farmer_profile)


@router.get("", response_model=list[FarmerResponse])
def list_farmers(
    q: Optional[str] = Query(default=None),
    village: Optional[str] = Query(default=None),
    district: Optional[str] = Query(default=None),
    verification_status: Optional[str] = Query(default=None),
    pass_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile:
            return []
        return [_to_farmer_response(current_user.farmer_profile)]

    if current_user.role not in {UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Only farmers, village agents, and admins can view farmer records.")

    query = db.query(Farmer).outerjoin(FarmerPass, FarmerPass.farmer_id == Farmer.id)
    if village:
        query = query.filter(Farmer.village.ilike(f"%{village}%"))
    if district:
        query = query.filter(Farmer.district.ilike(f"%{district}%"))
    if verification_status:
        query = query.filter(Farmer.verification_status == verification_status)
    if pass_id:
        query = query.filter(FarmerPass.pass_id.ilike(f"%{pass_id.strip()}%"))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Farmer.full_name.ilike(like),
                Farmer.phone.ilike(like),
                Farmer.village.ilike(like),
                Farmer.district.ilike(like),
                FarmerPass.pass_id.ilike(like),
            )
        )
    farmers = query.order_by(Farmer.id.desc()).limit(200).all()
    return [_to_farmer_response(f) for f in farmers]


@router.get("/{farmer_id}", response_model=FarmerResponse)
def get_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    farmer = db.query(Farmer).filter(Farmer.id == farmer_id).first()
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer not found.")

    if current_user.role == UserRole.FARMER.value and farmer.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot access another farmer's profile.")
    if current_user.role not in {UserRole.FARMER.value, UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
    return _to_farmer_response(farmer)


@router.patch("/{farmer_id}", response_model=FarmerResponse)
def update_farmer(
    farmer_id: int,
    payload: FarmerUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    farmer = db.query(Farmer).filter(Farmer.id == farmer_id).first()
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer not found.")

    if current_user.role == UserRole.FARMER.value and farmer.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot edit another farmer's profile.")
    if current_user.role not in {UserRole.FARMER.value, UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(farmer, field, value)

    if payload.district or payload.farm_location:
        lat, lon = resolve_coordinates(farmer.latitude, farmer.longitude, farmer.district, farmer.farm_location)
        farmer.latitude, farmer.longitude = lat, lon

    if payload.full_name and farmer.user:
        farmer.user.full_name = payload.full_name

    db.commit()
    db.refresh(farmer)
    return _to_farmer_response(farmer)


@router.post("/{farmer_id}/verify", response_model=FarmerResponse)
def verify_farmer(
    farmer_id: int,
    payload: FarmerVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    farmer = db.query(Farmer).filter(Farmer.id == farmer_id).first()
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer not found.")

    farmer.verification_status = payload.verification_status
    farmer.verified_by_user_id = current_user.id
    fp = ensure_farmer_pass(db, farmer, status="active" if payload.verification_status == "verified" else "pending")
    fp.registration_status = "active" if payload.verification_status == "verified" else payload.verification_status
    db.commit()
    db.refresh(farmer)
    return _to_farmer_response(farmer)
