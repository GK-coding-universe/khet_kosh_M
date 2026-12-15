from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.database import get_db
from app.models.logistics import Pickup, Vehicle
from app.models.marketplace import Order, OrderItem
from app.models.user import User, UserRole
from app.schemas.pickup import (
    PickupCreateRequest,
    PickupResponse,
    PickupStatusUpdateRequest,
    VehicleCreateRequest,
    VehicleResponse,
)
from app.services.notifications import notify_user_and_sms
from app.utils.phone import normalize_phone

router = APIRouter(prefix="/pickups", tags=["Pickups & Logistics"])


def _to_pickup_response(pk: Pickup) -> PickupResponse:
    return PickupResponse(
        id=pk.id,
        pickup_code=pk.pickup_code,
        order_id=pk.order_id,
        order_code=pk.order.order_code if pk.order else None,
        vehicle_id=pk.vehicle_id,
        vehicle_registration=pk.vehicle.registration_number if pk.vehicle else None,
        driver_name=pk.vehicle.driver_name if pk.vehicle else None,
        driver_phone=pk.vehicle.driver_phone if pk.vehicle else None,
        assigned_agent_id=pk.assigned_agent_id,
        collection_location=pk.collection_location,
        route_notes=pk.route_notes,
        is_collective_pickup=pk.is_collective_pickup,
        farmer_stops=pk.farmer_stops or [],
        scheduled_date=pk.scheduled_date,
        scheduled_slot=pk.scheduled_slot,
        collection_status=pk.collection_status,
        quantity_collected_tonnes=pk.quantity_collected_tonnes,
        estimated_transport_cost=pk.estimated_transport_cost,
        collected_at=pk.collected_at,
        created_at=pk.created_at,
    )


@router.get("/vehicles", response_model=list[VehicleResponse])
def list_vehicles(
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    return db.query(Vehicle).order_by(Vehicle.id.desc()).all()


@router.post("/vehicles", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED)
def create_vehicle(
    payload: VehicleCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    reg = payload.registration_number.strip().upper()
    if db.query(Vehicle).filter(Vehicle.registration_number == reg).first():
        raise HTTPException(status_code=409, detail="Vehicle with this registration number already exists.")
    driver_phone = normalize_phone(payload.driver_phone)
    vehicle = Vehicle(
        registration_number=reg,
        vehicle_type=payload.vehicle_type.strip(),
        capacity_tonnes=payload.capacity_tonnes,
        driver_name=payload.driver_name.strip(),
        driver_phone=driver_phone,
        base_location=payload.base_location.strip(),
        is_available=True,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


@router.post("", response_model=PickupResponse, status_code=status.HTTP_201_CREATED)
def schedule_pickup(
    payload: PickupCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value, UserRole.FARMER.value, UserRole.INDUSTRY.value)),
):
    order = db.query(Order).filter(Order.id == payload.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    if order.status not in {"accepted", "requested", "pending_verification"}:
        raise HTTPException(status_code=400, detail=f"Cannot schedule pickup when order is '{order.status}'.")

    if current_user.role in {UserRole.FARMER.value, UserRole.INDUSTRY.value}:
        # Allow farmer/industry to request pickup only if they own the order
        if current_user.role == UserRole.INDUSTRY.value and (
            not current_user.industry_profile or order.buyer_id != current_user.industry_profile.id
        ):
            raise HTTPException(status_code=403, detail="Forbidden.")
        if current_user.role == UserRole.FARMER.value:
            farmer_ids = {it.farmer_id for it in order.items}
            if not current_user.farmer_profile or current_user.farmer_profile.id not in farmer_ids:
                raise HTTPException(status_code=403, detail="Forbidden.")

    vehicle = None
    if payload.vehicle_id:
        vehicle = db.query(Vehicle).filter(Vehicle.id == payload.vehicle_id).first()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found.")

    stops = [
        {
            "farmer_id": it.farmer_id,
            "farmer_name": it.farmer.full_name if it.farmer else "Farmer",
            "listing_id": it.listing_id,
            "village": it.listing.village if it.listing else "",
            "district": it.listing.district if it.listing else "",
            "pickup_location": it.listing.pickup_location if it.listing else "",
            "quantity_tonnes": it.quantity_tonnes,
            "collected": False,
        }
        for it in order.items
    ]
    default_loc = payload.collection_location or (
        f"Collective route ({len(stops)} stops) -> {order.delivery_location}"
        if len(stops) > 1
        else (stops[0]["pickup_location"] if stops else order.delivery_location)
    )

    assigned_agent_id = payload.assigned_agent_id or (
        current_user.agent_profile.id if current_user.agent_profile else None
    )

    pickup = Pickup(
        pickup_code=f"KK-PKP-{uuid.uuid4().hex[:6].upper()}",
        order_id=order.id,
        vehicle_id=vehicle.id if vehicle else None,
        assigned_agent_id=assigned_agent_id,
        collection_location=default_loc,
        route_notes=payload.route_notes or (
            "Consolidated multi-farm pickup route to minimize transport cost." if len(stops) > 1 else None
        ),
        is_collective_pickup=len(stops) > 1 or order.is_collective,
        farmer_stops=stops,
        scheduled_date=payload.scheduled_date,
        scheduled_slot=payload.scheduled_slot,
        scheduled_at=datetime.now(timezone.utc),
        collection_status="scheduled",
        quantity_collected_tonnes=0.0,
        estimated_transport_cost=order.transportation_cost,
        updated_by_user_id=current_user.id,
    )
    db.add(pickup)

    # Sync order status when accepted
    if order.status == "accepted":
        history = list(order.status_history or [])
        history.append(
            {
                "status": "pickup_scheduled",
                "at": datetime.now(timezone.utc).isoformat(),
                "by_user_id": current_user.id,
                "note": f"Pickup {pickup.pickup_code} scheduled for {payload.scheduled_date} ({payload.scheduled_slot}).",
            }
        )
        order.status = "pickup_scheduled"
        order.status_history = history

    for it in order.items:
        notify_user_and_sms(
            db,
            event_type="pickup_scheduled",
            title="Pickup Scheduled",
            message=f"Pickup {pickup.pickup_code} scheduled on {payload.scheduled_date} ({payload.scheduled_slot}) at {default_loc}.",
            user_id=it.farmer.user_id,
            farmer_id=it.farmer_id,
            phone=it.farmer.phone,
            metadata={"pickup_code": pickup.pickup_code, "order_id": order.id},
        )

    db.commit()
    db.refresh(pickup)
    return _to_pickup_response(pickup)


@router.get("", response_model=list[PickupResponse])
def list_pickups(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = db.query(Pickup).join(Order, Pickup.order_id == Order.id)
    if current_user.role == UserRole.INDUSTRY.value:
        if not current_user.industry_profile:
            return []
        query = query.filter(Order.buyer_id == current_user.industry_profile.id)
    elif current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile:
            return []
        fid = current_user.farmer_profile.id
        query = query.join(OrderItem, OrderItem.order_id == Order.id).filter(OrderItem.farmer_id == fid).distinct()
    if status_filter:
        query = query.filter(Pickup.collection_status == status_filter)
    pickups = query.order_by(Pickup.id.desc()).limit(200).all()
    return [_to_pickup_response(pk) for pk in pickups]


@router.patch("/{pickup_id}/status", response_model=PickupResponse)
def update_pickup_status(
    pickup_id: int,
    payload: PickupStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    pickup = db.query(Pickup).filter(Pickup.id == pickup_id).first()
    if not pickup:
        raise HTTPException(status_code=404, detail="Pickup not found.")

    pickup.collection_status = payload.collection_status
    if payload.quantity_collected_tonnes is not None:
        pickup.quantity_collected_tonnes = payload.quantity_collected_tonnes
    if payload.vehicle_id is not None:
        vehicle = db.query(Vehicle).filter(Vehicle.id == payload.vehicle_id).first()
        if not vehicle:
            raise HTTPException(status_code=404, detail="Vehicle not found.")
        pickup.vehicle_id = vehicle.id
    if payload.route_notes is not None:
        pickup.route_notes = payload.route_notes
    pickup.updated_by_user_id = current_user.id

    if payload.collection_status in {"collected", "delivered"}:
        pickup.collected_at = datetime.now(timezone.utc)
        if pickup.quantity_collected_tonnes == 0:
            pickup.quantity_collected_tonnes = pickup.order.total_quantity_tonnes
        stops = []
        for s in pickup.farmer_stops or []:
            s_copy = dict(s)
            s_copy["collected"] = True
            stops.append(s_copy)
        pickup.farmer_stops = stops

    # Sync parent Order status
    order = pickup.order
    target_order_status = None
    if payload.collection_status in {"en_route", "partially_collected", "collected"}:
        target_order_status = "in_transit"
    elif payload.collection_status == "delivered":
        target_order_status = "delivered"

    if target_order_status and order.status != target_order_status and order.status not in {"completed", "cancelled"}:
        history = list(order.status_history or [])
        history.append(
            {
                "status": target_order_status,
                "at": datetime.now(timezone.utc).isoformat(),
                "by_user_id": current_user.id,
                "note": f"Pickup {pickup.pickup_code} status -> {payload.collection_status}",
            }
        )
        order.status = target_order_status
        order.status_history = history

    if payload.collection_status in {"collected", "delivered"}:
        for it in order.items:
            notify_user_and_sms(
                db,
                event_type="material_collected",
                title=f"Material {payload.collection_status.title()}",
                message=f"Pickup {pickup.pickup_code}: {pickup.quantity_collected_tonnes} t marked {payload.collection_status}.",
                user_id=it.farmer.user_id,
                farmer_id=it.farmer_id,
                phone=it.farmer.phone,
                metadata={"pickup_code": pickup.pickup_code},
            )

    db.commit()
    db.refresh(pickup)
    return _to_pickup_response(pickup)
