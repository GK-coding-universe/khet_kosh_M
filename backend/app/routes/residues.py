from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, get_current_user_optional, require_roles
from app.database import get_db
from app.integrations.storage import storage_status, upload_residue_image
from app.models.residue import ResidueListing, ResidueType
from app.models.user import Farmer, User, UserRole
from app.schemas.residue import (
    PriceEstimateRequest,
    PriceEstimateResponse,
    ResidueListingCreate,
    ResidueListingResponse,
    ResidueListingUpdate,
    ResidueTypeResponse,
    ResidueVerifyRequest,
)
from app.services.notifications import notify_user_and_sms
from app.services.pricing import calculate_transparent_pricing, to_tonnes
from app.services.residue_ai import analyze_residue_image
from app.utils.geo import KNOWN_LOCATIONS, haversine_km, resolve_coordinates

router = APIRouter(prefix="/residues", tags=["Agricultural Residues"])


def _to_listing_response(lst: ResidueListing) -> ResidueListingResponse:
    rt = lst.residue_type
    farmer = lst.farmer
    return ResidueListingResponse(
        id=lst.id,
        listing_code=lst.listing_code,
        farmer_id=lst.farmer_id,
        farmer_name=farmer.full_name if farmer else None,
        farmer_pass_id=farmer.farmer_pass.pass_id if farmer and farmer.farmer_pass else None,
        residue_type_id=lst.residue_type_id,
        residue_type_name=rt.name if rt else "Residue",
        residue_category=rt.category if rt else "Straw",
        residue_emoji=rt.emoji if rt else "🌾",
        accent_color=rt.accent_color if rt else "#d9b25f",
        source_channel=lst.source_channel,
        total_quantity=lst.total_quantity,
        available_quantity=lst.available_quantity,
        quantity_unit=lst.quantity_unit,
        moisture_percent=lst.moisture_percent,
        quality_grade=lst.quality_grade,
        quality_notes=lst.quality_notes,
        harvest_date=lst.harvest_date,
        storage_condition=lst.storage_condition,
        village=lst.village,
        district=lst.district,
        state=lst.state,
        pickup_location=lst.pickup_location,
        latitude=lst.latitude,
        longitude=lst.longitude,
        image_urls=lst.image_urls or [],
        ai_identified_type=lst.ai_identified_type,
        ai_confidence=lst.ai_confidence,
        availability_status=lst.availability_status,
        estimated_price_per_tonne=lst.estimated_price_per_tonne,
        estimated_total_price=lst.estimated_total_price,
        verification_status=lst.verification_status,
        verified_at=lst.verified_at,
        verification_notes=lst.verification_notes,
        created_at=lst.created_at,
    )


@router.get("/types", response_model=list[ResidueTypeResponse])
def list_residue_types(db: Session = Depends(get_db)):
    return db.query(ResidueType).filter(ResidueType.is_active == True).order_by(ResidueType.id.asc()).all()  # noqa: E712


@router.post("/estimate-price", response_model=PriceEstimateResponse)
def estimate_price(payload: PriceEstimateRequest, db: Session = Depends(get_db)):
    rt = None
    if payload.residue_type_id:
        rt = db.query(ResidueType).filter(ResidueType.id == payload.residue_type_id).first()
    elif payload.residue_name:
        rt = db.query(ResidueType).filter(ResidueType.name.ilike(payload.residue_name.strip())).first()
    if not rt:
        raise HTTPException(status_code=404, detail="Residue type not found.")

    dist = payload.distance_km
    if dist is None and payload.district:
        lat, lon = resolve_coordinates(None, None, payload.district, payload.district)
        if lat is not None and lon is not None:
            # Estimate distance from district center to nearest major bio-hub (Pune/Delhi)
            hub = KNOWN_LOCATIONS["pune"] if lat < 24 else KNOWN_LOCATIONS["delhi"]
            dist = max(15.0, min(650.0, haversine_km(lat, lon, hub[0], hub[1], 45.0)))

    bd = calculate_transparent_pricing(
        base_price_per_tonne=rt.base_price_per_tonne,
        quantity=payload.quantity,
        unit=payload.unit,
        quality_grade=payload.quality_grade,
        moisture_percent=payload.moisture_percent,
        distance_km=dist,
    )
    return PriceEstimateResponse(
        residue_name=rt.name,
        quantity_tonnes=bd.quantity_tonnes,
        base_rate_per_tonne=bd.base_rate_per_tonne,
        effective_rate_per_tonne=bd.effective_rate_per_tonne,
        gross_value=bd.gross_value,
        distance_km=bd.distance_km,
        transport_cost=bd.transport_cost,
        service_commission=bd.service_commission,
        handling_charges=bd.handling_charges,
        net_farmer_payout=bd.net_farmer_payout,
        rules_applied=bd.rules_applied,
    )


@router.post("/identify-image")
async def identify_residue_image(
    file: UploadFile = File(...),
    save_upload: bool = Query(default=False),
    db: Session = Depends(get_db),
    _user: User | None = Depends(get_current_user_optional),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload a valid image file (JPG, PNG, WebP).")
    content = await file.read()
    if len(content) == 0 or len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image size must be between 1 byte and 10 MB.")

    analysis = await analyze_residue_image(content, file.filename or "", file.content_type)
    matched_type = (
        db.query(ResidueType)
        .filter(ResidueType.name.ilike(analysis.get("identified_residue_type", "")))
        .first()
    )
    if matched_type:
        analysis["residue_type_id"] = matched_type.id
        analysis["base_price_per_tonne"] = matched_type.base_price_per_tonne

    if save_upload:
        stored = await upload_residue_image(content, file.filename or "residue.jpg", file.content_type)
        analysis["uploaded_url"] = stored.url
        analysis["storage_provider"] = stored.provider
    else:
        analysis["storage_status"] = storage_status()
    return analysis


@router.post("/upload-image")
async def upload_image_endpoint(
    file: UploadFile = File(...),
    _user: User = Depends(get_current_active_user),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image uploads are allowed.")
    content = await file.read()
    if len(content) == 0 or len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image size must be between 1 byte and 10 MB.")
    stored = await upload_residue_image(content, file.filename or "residue.jpg", file.content_type)
    return {"url": stored.url, "provider": stored.provider, "object_key": stored.object_key}


@router.get("", response_model=list[ResidueListingResponse])
def list_residues(
    q: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    residue_type_id: Optional[int] = Query(default=None),
    max_price: Optional[float] = Query(default=None),
    min_quantity: Optional[float] = Query(default=None),
    verification_status: Optional[str] = Query(default=None),
    farmer_id: Optional[int] = Query(default=None),
    include_unavailable: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    query = db.query(ResidueListing).join(ResidueType, ResidueListing.residue_type_id == ResidueType.id)
    if not include_unavailable:
        query = query.filter(
            ResidueListing.available_quantity > 0,
            ResidueListing.availability_status.in_(["available", "limited", "reserved"]),
        )
    if farmer_id:
        query = query.filter(ResidueListing.farmer_id == farmer_id)
    if residue_type_id:
        query = query.filter(ResidueListing.residue_type_id == residue_type_id)
    if category:
        query = query.filter(ResidueType.category.ilike(category.strip()))
    if verification_status:
        query = query.filter(ResidueListing.verification_status == verification_status)
    if max_price and max_price > 0:
        query = query.filter(ResidueListing.estimated_price_per_tonne <= max_price)
    if min_quantity and min_quantity > 0:
        query = query.filter(ResidueListing.available_quantity >= min_quantity)
    if location:
        loc_like = f"%{location.strip()}%"
        query = query.filter(
            or_(
                ResidueListing.district.ilike(loc_like),
                ResidueListing.village.ilike(loc_like),
                ResidueListing.state.ilike(loc_like),
                ResidueListing.pickup_location.ilike(loc_like),
            )
        )
    if q:
        q_like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                ResidueType.name.ilike(q_like),
                ResidueType.category.ilike(q_like),
                ResidueListing.village.ilike(q_like),
                ResidueListing.district.ilike(q_like),
                ResidueListing.listing_code.ilike(q_like),
            )
        )

    items = query.order_by(ResidueListing.id.desc()).limit(200).all()
    return [_to_listing_response(item) for item in items]


@router.post("", response_model=ResidueListingResponse, status_code=status.HTTP_201_CREATED)
def create_residue_listing(
    payload: ResidueListingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.FARMER.value, UserRole.AGENT.value, UserRole.ADMIN.value)
    ),
):
    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile:
            raise HTTPException(status_code=404, detail="Farmer profile not found.")
        farmer = current_user.farmer_profile
    else:
        if not payload.farmer_id:
            raise HTTPException(status_code=400, detail="farmer_id is required when an agent or admin creates a listing.")
        farmer = db.query(Farmer).filter(Farmer.id == payload.farmer_id).first()
        if not farmer:
            raise HTTPException(status_code=404, detail="Target farmer not found.")

    rt = db.query(ResidueType).filter(ResidueType.id == payload.residue_type_id).first()
    if not rt:
        raise HTTPException(status_code=404, detail="Residue type not found.")

    qty_tonnes = to_tonnes(payload.total_quantity, payload.quantity_unit)
    pricing = calculate_transparent_pricing(
        base_price_per_tonne=rt.base_price_per_tonne,
        quantity=qty_tonnes,
        unit="tonnes",
        quality_grade=payload.quality_grade,
        moisture_percent=payload.moisture_percent,
    )

    village = payload.village or farmer.village
    district = payload.district or farmer.district
    state = payload.state or farmer.state
    pickup_loc = payload.pickup_location or farmer.farm_location or f"{village}, {district}"
    lat, lon = resolve_coordinates(
        payload.latitude or farmer.latitude,
        payload.longitude or farmer.longitude,
        district,
        pickup_loc,
    )

    is_agent_created = current_user.role in {UserRole.AGENT.value, UserRole.ADMIN.value}
    listing = ResidueListing(
        listing_code=f"KK-RES-{uuid.uuid4().hex[:6].upper()}",
        farmer_id=farmer.id,
        residue_type_id=rt.id,
        created_by_user_id=current_user.id,
        source_channel="agent" if current_user.role == UserRole.AGENT.value else "web",
        total_quantity=qty_tonnes,
        available_quantity=qty_tonnes,
        quantity_unit="tonnes",
        moisture_percent=payload.moisture_percent,
        quality_grade=payload.quality_grade,
        quality_notes=payload.quality_notes,
        harvest_date=payload.harvest_date,
        storage_condition=payload.storage_condition,
        village=village,
        district=district,
        state=state,
        pickup_location=pickup_loc,
        latitude=lat,
        longitude=lon,
        image_urls=payload.image_urls,
        ai_identified_type=payload.ai_identified_type,
        ai_confidence=payload.ai_confidence,
        availability_status="available" if qty_tonnes > 0 else "sold_out",
        estimated_price_per_tonne=pricing.effective_rate_per_tonne,
        estimated_total_price=pricing.gross_value,
        verification_status="verified" if is_agent_created else "pending_verification",
        verified_by_agent_id=current_user.agent_profile.id if current_user.agent_profile else None,
        verified_at=datetime.now(timezone.utc) if is_agent_created else None,
    )
    db.add(listing)
    db.flush()

    notify_user_and_sms(
        db,
        event_type="listing_created",
        title="Residue Listing Created",
        message=f"Listing {listing.listing_code} ({qty_tonnes} t {rt.name}) created. Status: {listing.verification_status}.",
        user_id=farmer.user_id,
        farmer_id=farmer.id,
        phone=farmer.phone,
        metadata={"listing_id": listing.id, "listing_code": listing.listing_code},
    )
    db.commit()
    db.refresh(listing)
    return _to_listing_response(listing)


@router.get("/{listing_id}", response_model=ResidueListingResponse)
def get_residue_listing(listing_id: int, db: Session = Depends(get_db)):
    listing = db.query(ResidueListing).filter(ResidueListing.id == listing_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Residue listing not found.")
    return _to_listing_response(listing)


@router.patch("/{listing_id}", response_model=ResidueListingResponse)
def update_residue_listing(
    listing_id: int,
    payload: ResidueListingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.FARMER.value, UserRole.AGENT.value, UserRole.ADMIN.value)
    ),
):
    listing = db.query(ResidueListing).filter(ResidueListing.id == listing_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Residue listing not found.")

    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile or listing.farmer_id != current_user.farmer_profile.id:
            raise HTTPException(status_code=403, detail="Cannot edit another farmer's residue listing.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(listing, field, value)

    if listing.available_quantity <= 0:
        listing.available_quantity = 0
        listing.availability_status = "sold_out"
    elif listing.available_quantity > listing.total_quantity:
        listing.total_quantity = listing.available_quantity

    pricing = calculate_transparent_pricing(
        base_price_per_tonne=listing.residue_type.base_price_per_tonne,
        quantity=listing.available_quantity or listing.total_quantity,
        unit="tonnes",
        quality_grade=listing.quality_grade,
        moisture_percent=listing.moisture_percent,
    )
    listing.estimated_price_per_tonne = pricing.effective_rate_per_tonne
    listing.estimated_total_price = pricing.gross_value

    db.commit()
    db.refresh(listing)
    return _to_listing_response(listing)


@router.delete("/{listing_id}", status_code=status.HTTP_200_OK)
def delete_residue_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.FARMER.value, UserRole.AGENT.value, UserRole.ADMIN.value)
    ),
):
    listing = db.query(ResidueListing).filter(ResidueListing.id == listing_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Residue listing not found.")

    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile or listing.farmer_id != current_user.farmer_profile.id:
            raise HTTPException(status_code=403, detail="Cannot delete another farmer's listing.")

    db.delete(listing)
    db.commit()
    return {"message": f"Listing {listing.listing_code} deleted."}


@router.post("/{listing_id}/verify", response_model=ResidueListingResponse)
def verify_residue_listing(
    listing_id: int,
    payload: ResidueVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    listing = db.query(ResidueListing).filter(ResidueListing.id == listing_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Residue listing not found.")

    listing.verification_status = payload.verification_status
    if payload.quality_grade:
        listing.quality_grade = payload.quality_grade
    if payload.moisture_percent is not None:
        listing.moisture_percent = payload.moisture_percent
    if payload.verification_notes:
        listing.verification_notes = payload.verification_notes

    listing.verified_by_agent_id = current_user.agent_profile.id if current_user.agent_profile else None
    listing.verified_at = datetime.now(timezone.utc)
    if payload.verification_status == "verified" and listing.availability_status == "draft":
        listing.availability_status = "available"

    pricing = calculate_transparent_pricing(
        base_price_per_tonne=listing.residue_type.base_price_per_tonne,
        quantity=listing.available_quantity or listing.total_quantity,
        unit="tonnes",
        quality_grade=listing.quality_grade,
        moisture_percent=listing.moisture_percent,
    )
    listing.estimated_price_per_tonne = pricing.effective_rate_per_tonne
    listing.estimated_total_price = pricing.gross_value

    notify_user_and_sms(
        db,
        event_type="listing_verified",
        title="Residue Listing Verification Update",
        message=f"Your listing {listing.listing_code} status is now: {listing.verification_status}.",
        user_id=listing.farmer.user_id,
        farmer_id=listing.farmer_id,
        phone=listing.farmer.phone,
        metadata={"listing_id": listing.id, "verification_status": listing.verification_status},
    )
    db.commit()
    db.refresh(listing)
    return _to_listing_response(listing)
