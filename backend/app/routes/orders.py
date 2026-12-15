from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.database import get_db
from app.models.marketplace import IndustryRequirement, Order, OrderItem
from app.models.payment import Payment
from app.models.residue import ResidueListing
from app.models.user import Industry, User, UserRole
from app.schemas.order import (
    OrderCreateRequest,
    OrderItemResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
)
from app.services.notifications import notify_user_and_sms
from app.services.pricing import calculate_transparent_pricing
from app.utils.geo import haversine_km

router = APIRouter(prefix="/orders", tags=["Orders"])

ALLOWED_TRANSITIONS = {
    "requested": {"pending_verification", "accepted", "cancelled"},
    "pending_verification": {"accepted", "cancelled"},
    "accepted": {"pickup_scheduled", "cancelled"},
    "pickup_scheduled": {"in_transit", "cancelled"},
    "in_transit": {"delivered", "cancelled"},
    "delivered": {"completed"},
    "completed": set(),
    "cancelled": set(),
}


def _to_order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        order_code=order.order_code,
        buyer_id=order.buyer_id,
        buyer_name=order.buyer.industry_name if order.buyer else None,
        requirement_id=order.requirement_id,
        residue_type_id=order.residue_type_id,
        residue_type_name=order.residue_type.name if order.residue_type else None,
        is_collective=order.is_collective,
        total_quantity_tonnes=order.total_quantity_tonnes,
        agreed_price_per_tonne=order.agreed_price_per_tonne,
        subtotal_amount=order.subtotal_amount,
        transportation_cost=order.transportation_cost,
        service_commission=order.service_commission,
        handling_charges=order.handling_charges,
        total_buyer_amount=order.total_buyer_amount,
        net_farmer_payout=order.net_farmer_payout,
        status=order.status,
        delivery_location=order.delivery_location,
        delivery_notes=order.delivery_notes,
        payment_status=order.payment_status,
        status_history=order.status_history or [],
        ordered_at=order.ordered_at,
        items=[
            OrderItemResponse(
                id=it.id,
                listing_id=it.listing_id,
                farmer_id=it.farmer_id,
                farmer_name=it.farmer.full_name if it.farmer else None,
                village=it.farmer.village if it.farmer else None,
                quantity_tonnes=it.quantity_tonnes,
                agreed_rate_per_tonne=it.agreed_rate_per_tonne,
                gross_amount=it.gross_amount,
                transport_share=it.transport_share,
                commission_share=it.commission_share,
                handling_share=it.handling_share,
                net_farmer_amount=it.net_farmer_amount,
            )
            for it in order.items
        ],
    )


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INDUSTRY.value, UserRole.ADMIN.value)),
):
    if current_user.role == UserRole.INDUSTRY.value:
        buyer = current_user.industry_profile
    else:
        buyer = db.query(Industry).filter(Industry.id == payload.buyer_id).first() if payload.buyer_id else None
    if not buyer:
        raise HTTPException(status_code=404, detail="Industry buyer profile not found.")

    listings_map: dict[int, ResidueListing] = {}
    residue_type_ids = set()
    for item_req in payload.items:
        listing = db.query(ResidueListing).filter(ResidueListing.id == item_req.listing_id).first()
        if not listing:
            raise HTTPException(status_code=404, detail=f"Residue listing {item_req.listing_id} not found.")
        if listing.availability_status in {"sold_out", "draft"} or listing.available_quantity <= 0:
            raise HTTPException(
                status_code=400,
                detail=f"Listing {listing.listing_code} is unavailable ({listing.availability_status}).",
            )
        if item_req.quantity_tonnes > listing.available_quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Requested {item_req.quantity_tonnes} t exceeds available {listing.available_quantity} t on {listing.listing_code}.",
            )
        listings_map[listing.id] = listing
        residue_type_ids.add(listing.residue_type_id)

    if len(residue_type_ids) != 1:
        raise HTTPException(status_code=400, detail="All items in one order must share the same residue type.")

    residue_type_id = next(iter(residue_type_ids))
    is_collective = len({listings_map[it.listing_id].farmer_id for it in payload.items}) > 1
    any_unverified = any(listings_map[it.listing_id].verification_status != "verified" for it in payload.items)
    initial_status = "pending_verification" if any_unverified else "requested"

    total_qty = 0.0
    subtotal = 0.0
    total_transport = 0.0
    total_commission = 0.0
    total_handling = 0.0
    total_net_payout = 0.0

    computed_items = []
    for item_req in payload.items:
        listing = listings_map[item_req.listing_id]
        dist = haversine_km(buyer.latitude, buyer.longitude, listing.latitude, listing.longitude, fallback_km=45.0)
        base_rate = item_req.agreed_rate_per_tonne or listing.estimated_price_per_tonne
        bd = calculate_transparent_pricing(
            base_price_per_tonne=base_rate,
            quantity=item_req.quantity_tonnes,
            unit="tonnes",
            quality_grade="standard" if item_req.agreed_rate_per_tonne else listing.quality_grade,
            moisture_percent=None if item_req.agreed_rate_per_tonne else listing.moisture_percent,
            distance_km=dist,
        )
        transport_cost = round(bd.transport_cost * (0.85 if is_collective else 1.0), 2)
        net_amount = round(max(0.0, bd.gross_value - transport_cost - bd.service_commission - bd.handling_charges), 2)

        total_qty = round(total_qty + item_req.quantity_tonnes, 4)
        subtotal = round(subtotal + bd.gross_value, 2)
        total_transport = round(total_transport + transport_cost, 2)
        total_commission = round(total_commission + bd.service_commission, 2)
        total_handling = round(total_handling + bd.handling_charges, 2)
        total_net_payout = round(total_net_payout + net_amount, 2)

        computed_items.append(
            {
                "listing": listing,
                "quantity_tonnes": item_req.quantity_tonnes,
                "rate": bd.effective_rate_per_tonne,
                "gross": bd.gross_value,
                "transport": transport_cost,
                "commission": bd.service_commission,
                "handling": bd.handling_charges,
                "net": net_amount,
            }
        )

        # Reserve quantity immediately so unavailable quantities cannot be double-sold
        listing.available_quantity = round(listing.available_quantity - item_req.quantity_tonnes, 4)
        if listing.available_quantity <= 0:
            listing.available_quantity = 0.0
            listing.availability_status = "sold_out"
        elif listing.available_quantity < listing.total_quantity * 0.35:
            listing.availability_status = "limited"

    avg_rate = round(subtotal / total_qty, 2) if total_qty > 0 else 0.0
    now_iso = datetime.now(timezone.utc).isoformat()
    order = Order(
        order_code=f"KK-ORD-{uuid.uuid4().hex[:6].upper()}",
        buyer_id=buyer.id,
        requirement_id=payload.requirement_id,
        residue_type_id=residue_type_id,
        is_collective=is_collective,
        total_quantity_tonnes=total_qty,
        agreed_price_per_tonne=avg_rate,
        subtotal_amount=subtotal,
        transportation_cost=total_transport,
        service_commission=total_commission,
        handling_charges=total_handling,
        total_buyer_amount=subtotal,
        net_farmer_payout=total_net_payout,
        status=initial_status,
        delivery_location=payload.delivery_location or buyer.preferred_collection_location or buyer.location,
        delivery_notes=payload.delivery_notes,
        payment_status="pending",
        status_history=[
            {
                "status": initial_status,
                "at": now_iso,
                "by_user_id": current_user.id,
                "note": "Purchase request submitted; awaiting verification and approval.",
            }
        ],
    )
    db.add(order)
    db.flush()

    if payload.requirement_id:
        req = db.query(IndustryRequirement).filter(IndustryRequirement.id == payload.requirement_id).first()
        if req:
            req.fulfilled_quantity_tonnes = round(req.fulfilled_quantity_tonnes + total_qty, 4)
            req.status = "fulfilled" if req.fulfilled_quantity_tonnes >= req.required_quantity_tonnes else "partially_matched"

    for ci in computed_items:
        listing = ci["listing"]
        oi = OrderItem(
            order_id=order.id,
            listing_id=listing.id,
            farmer_id=listing.farmer_id,
            quantity_tonnes=ci["quantity_tonnes"],
            agreed_rate_per_tonne=ci["rate"],
            gross_amount=ci["gross"],
            transport_share=ci["transport"],
            commission_share=ci["commission"],
            handling_share=ci["handling"],
            net_farmer_amount=ci["net"],
        )
        db.add(oi)

        # Create pending payment tracking record for each farmer item
        pay = Payment(
            transaction_code=f"KK-TXN-{uuid.uuid4().hex[:6].upper()}",
            order_id=order.id,
            farmer_id=listing.farmer_id,
            buyer_id=buyer.id,
            total_amount=ci["net"],
            agreed_rate=ci["rate"],
            payment_method="escrow_pending",
            payment_status="pending",
            gateway_verified=False,
        )
        db.add(pay)

        notify_user_and_sms(
            db,
            event_type="purchase_request",
            title="New Industry Purchase Request",
            message=f"{buyer.industry_name} requested {ci['quantity_tonnes']} t for Order {order.order_code}.",
            user_id=listing.farmer.user_id,
            farmer_id=listing.farmer_id,
            phone=listing.farmer.phone,
            metadata={"order_id": order.id, "order_code": order.order_code},
        )

    db.commit()
    db.refresh(order)
    return _to_order_response(order)


@router.get("", response_model=list[OrderResponse])
def list_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = db.query(Order)
    if current_user.role == UserRole.INDUSTRY.value:
        if not current_user.industry_profile:
            return []
        query = query.filter(Order.buyer_id == current_user.industry_profile.id)
    elif current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile:
            return []
        farmer_id = current_user.farmer_profile.id
        query = query.join(OrderItem, OrderItem.order_id == Order.id).filter(OrderItem.farmer_id == farmer_id).distinct()
    elif current_user.role not in {UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Unauthorized role.")

    if status_filter:
        query = query.filter(Order.status == status_filter)
    orders = query.order_by(Order.id.desc()).limit(200).all()
    return [_to_order_response(o) for o in orders]


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    if current_user.role == UserRole.INDUSTRY.value:
        if not current_user.industry_profile or order.buyer_id != current_user.industry_profile.id:
            raise HTTPException(status_code=403, detail="Cannot view another industry's order.")
    elif current_user.role == UserRole.FARMER.value:
        farmer_ids = {it.farmer_id for it in order.items}
        if not current_user.farmer_profile or current_user.farmer_profile.id not in farmer_ids:
            raise HTTPException(status_code=403, detail="Cannot view another farmer's order.")
    return _to_order_response(order)


@router.patch("/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    if payload.status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition order from '{order.status}' to '{payload.status}'.",
        )

    # Role permission check per action
    if current_user.role == UserRole.INDUSTRY.value:
        if not current_user.industry_profile or order.buyer_id != current_user.industry_profile.id:
            raise HTTPException(status_code=403, detail="Forbidden.")
        if payload.status != "cancelled":
            raise HTTPException(status_code=403, detail="Industries can only cancel their own pending orders.")
    elif current_user.role == UserRole.FARMER.value:
        farmer_ids = {it.farmer_id for it in order.items}
        if not current_user.farmer_profile or current_user.farmer_profile.id not in farmer_ids:
            raise HTTPException(status_code=403, detail="Forbidden.")
        if payload.status not in {"accepted", "cancelled"} or order.is_collective:
            raise HTTPException(status_code=403, detail="Collective or logistics status updates require an agent or admin.")
    elif current_user.role not in {UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")

    if payload.status == "accepted":
        # Verify all listings are verified before accepting
        unverified = [it.listing.listing_code for it in order.items if it.listing.verification_status != "verified"]
        if unverified and current_user.role == UserRole.INDUSTRY.value:
            raise HTTPException(status_code=400, detail=f"Listings awaiting verification: {', '.join(unverified)}")

    if payload.status == "cancelled":
        for it in order.items:
            listing = it.listing
            listing.available_quantity = round(listing.available_quantity + it.quantity_tonnes, 4)
            listing.availability_status = "available"
        for pay in order.payments:
            if pay.payment_status in {"pending", "processing"}:
                pay.payment_status = "failed"
                pay.notes = "Order cancelled"

    history = list(order.status_history or [])
    history.append(
        {
            "status": payload.status,
            "at": datetime.now(timezone.utc).isoformat(),
            "by_user_id": current_user.id,
            "note": payload.note or f"Status updated to {payload.status}",
        }
    )
    order.status = payload.status
    order.status_history = history

    if payload.status == "accepted":
        notify_user_and_sms(
            db,
            event_type="order_accepted",
            title="Order Accepted",
            message=f"Order {order.order_code} has been accepted and is ready for pickup scheduling.",
            user_id=order.buyer.user_id if order.buyer else None,
            phone=order.buyer.phone if order.buyer else None,
            metadata={"order_id": order.id, "order_code": order.order_code},
        )
        for it in order.items:
            notify_user_and_sms(
                db,
                event_type="order_accepted",
                title="Order Accepted",
                message=f"Your residue order {order.order_code} ({it.quantity_tonnes} t) is accepted.",
                user_id=it.farmer.user_id,
                farmer_id=it.farmer_id,
                phone=it.farmer.phone,
                metadata={"order_id": order.id},
            )

    db.commit()
    db.refresh(order)
    return _to_order_response(order)
