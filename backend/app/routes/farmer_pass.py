from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.database import get_db
from app.models.logistics import Pickup
from app.models.marketplace import Order, OrderItem
from app.models.payment import Payment
from app.models.residue import ResidueListing
from app.models.user import Farmer, FarmerPass, User, UserRole
from app.schemas.farmer_pass import FarmerPassResponse
from app.services.farmer_pass import ensure_farmer_pass, generate_qr_data_url

router = APIRouter(prefix="/farmer-pass", tags=["Farmer Pass"])


def _assemble_pass_response(db: Session, farmer: Farmer) -> FarmerPassResponse:
    fp = ensure_farmer_pass(db, farmer)
    db.commit()
    db.refresh(fp)

    listings = (
        db.query(ResidueListing)
        .filter(ResidueListing.farmer_id == farmer.id)
        .order_by(ResidueListing.id.desc())
        .all()
    )
    order_items = (
        db.query(OrderItem)
        .filter(OrderItem.farmer_id == farmer.id)
        .order_by(OrderItem.id.desc())
        .all()
    )
    order_ids = list({item.order_id for item in order_items})
    orders = db.query(Order).filter(Order.id.in_(order_ids)).order_by(Order.id.desc()).all() if order_ids else []
    payments = (
        db.query(Payment)
        .filter(Payment.farmer_id == farmer.id)
        .order_by(Payment.id.desc())
        .all()
    )
    pickups = (
        db.query(Pickup)
        .filter(Pickup.order_id.in_(order_ids))
        .order_by(Pickup.id.desc())
        .all()
        if order_ids
        else []
    )

    return FarmerPassResponse(
        pass_id=fp.pass_id,
        farmer_id=farmer.id,
        farmer_name=farmer.full_name,
        phone=farmer.phone,
        village=farmer.village,
        district=farmer.district,
        state=farmer.state,
        preferred_language=farmer.preferred_language,
        fpo_or_cooperative=farmer.fpo_or_cooperative,
        verification_status=farmer.verification_status,
        registration_status=fp.registration_status,
        issued_at=fp.issued_at,
        qr_payload=fp.qr_payload,
        qr_image_data_url=generate_qr_data_url(fp.qr_payload),
        residue_listings=[
            {
                "id": lst.id,
                "listing_code": lst.listing_code,
                "residue_type": lst.residue_type.name if lst.residue_type else None,
                "available_quantity": lst.available_quantity,
                "quantity_unit": lst.quantity_unit,
                "availability_status": lst.availability_status,
                "verification_status": lst.verification_status,
                "estimated_price_per_tonne": lst.estimated_price_per_tonne,
            }
            for lst in listings
        ],
        order_history=[
            {
                "order_id": o.id,
                "order_code": o.order_code,
                "status": o.status,
                "total_quantity_tonnes": o.total_quantity_tonnes,
                "payment_status": o.payment_status,
                "ordered_at": o.ordered_at.isoformat() if o.ordered_at else None,
            }
            for o in orders
        ],
        transaction_history=[
            {
                "transaction_code": p.transaction_code,
                "order_id": p.order_id,
                "total_amount": p.total_amount,
                "payment_status": p.payment_status,
                "payment_method": p.payment_method,
                "transaction_date": p.transaction_date.isoformat() if p.transaction_date else None,
            }
            for p in payments
        ],
        collection_status_summary=[
            {
                "pickup_code": pk.pickup_code,
                "order_id": pk.order_id,
                "scheduled_date": pk.scheduled_date.isoformat(),
                "collection_status": pk.collection_status,
                "quantity_collected_tonnes": pk.quantity_collected_tonnes,
            }
            for pk in pickups
        ],
    )


@router.get("/me", response_model=FarmerPassResponse)
def get_my_farmer_pass(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
):
    if not current_user.farmer_profile:
        raise HTTPException(status_code=404, detail="Farmer profile not found.")
    return _assemble_pass_response(db, current_user.farmer_profile)


@router.get("/search", response_model=list[dict])
def search_farmer_passes(
    pass_id: Optional[str] = Query(default=None),
    phone: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    query = db.query(FarmerPass).join(Farmer, FarmerPass.farmer_id == Farmer.id)
    if pass_id:
        query = query.filter(FarmerPass.pass_id.ilike(f"%{pass_id.strip()}%"))
    if phone:
        query = query.filter(Farmer.phone.ilike(f"%{phone.strip()}%"))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            (FarmerPass.pass_id.ilike(like))
            | (Farmer.full_name.ilike(like))
            | (Farmer.phone.ilike(like))
            | (Farmer.village.ilike(like))
        )
    passes = query.order_by(FarmerPass.id.desc()).limit(50).all()
    return [
        {
            "pass_id": p.pass_id,
            "farmer_id": p.farmer_id,
            "farmer_name": p.farmer.full_name,
            "phone": p.farmer.phone,
            "village": p.farmer.village,
            "district": p.farmer.district,
            "state": p.farmer.state,
            "registration_status": p.registration_status,
            "verification_status": p.farmer.verification_status,
        }
        for p in passes
    ]


@router.get("/{pass_id}", response_model=FarmerPassResponse)
def get_farmer_pass_by_id(
    pass_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    fp = db.query(FarmerPass).filter(FarmerPass.pass_id == pass_id.strip()).first()
    if not fp:
        raise HTTPException(status_code=404, detail="Farmer Pass not found.")
    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile or current_user.farmer_profile.id != fp.farmer_id:
            raise HTTPException(status_code=403, detail="Cannot view another farmer's pass.")
    elif current_user.role not in {UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Insufficient permissions to view Farmer Pass.")
    return _assemble_pass_response(db, fp.farmer)
