from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai_agent.voice_pipeline import pipeline_capabilities
from app.auth.security import require_roles
from app.database import get_db
from app.integrations.payment_gateway import payment_gateway_status
from app.integrations.storage import storage_status
from app.integrations.telephony import telephony_status
from app.models.calling import Call
from app.models.logistics import Pickup
from app.models.marketplace import IndustryRequirement, Order
from app.models.payment import Payment
from app.models.residue import ResidueListing
from app.models.user import Agent, Farmer, Industry, User, UserRole
from app.schemas.admin import AdminAnalyticsResponse, VillageAvailabilityRow

router = APIRouter(prefix="/admin", tags=["Admin Dashboard & Analytics"])


@router.get("/public-impact")
def get_public_impact_metrics(db: Session = Depends(get_db)):
    """Real database metrics for the public landing page impact counters & buyer preview."""
    total_tonnes = (
        db.query(func.coalesce(func.sum(ResidueListing.total_quantity), 0.0)).scalar() or 0.0
    )
    farmers_count = db.query(func.count(Farmer.id)).scalar() or 0
    industries_count = db.query(func.count(Industry.id)).scalar() or 0
    completed_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status.in_(["delivered", "completed"]))
        .scalar()
        or 0
    )
    open_requirements = (
        db.query(func.count(IndustryRequirement.id))
        .filter(IndustryRequirement.status.in_(["open", "partially_matched"]))
        .scalar()
        or 0
    )
    orders_in_transit = (
        db.query(func.count(Order.id))
        .filter(Order.status.in_(["pickup_scheduled", "in_transit"]))
        .scalar()
        or 0
    )
    recent_orders = db.query(Order).order_by(Order.id.desc()).limit(3).all()

    return {
        "tonnes_listed": round(float(total_tonnes), 1),
        "farmers_connected": int(farmers_count),
        "industrial_buyers": int(industries_count),
        "orders_completed": int(completed_orders),
        "open_requirements": int(open_requirements),
        "orders_in_transit": int(orders_in_transit),
        "recent_orders": [
            {
                "order_code": o.order_code,
                "status": o.status,
                "payment_status": o.payment_status,
                "total_quantity_tonnes": o.total_quantity_tonnes,
            }
            for o in recent_orders
        ],
    }


@router.get("/analytics", response_model=AdminAnalyticsResponse)
def get_admin_analytics(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.AGENT.value)),
):
    total_farmers = db.query(func.count(Farmer.id)).scalar() or 0
    total_industries = db.query(func.count(Industry.id)).scalar() or 0
    total_agents = db.query(func.count(Agent.id)).scalar() or 0
    total_listings = db.query(func.count(ResidueListing.id)).scalar() or 0
    pending_verif = (
        db.query(func.count(ResidueListing.id))
        .filter(ResidueListing.verification_status == "pending_verification")
        .scalar()
        or 0
    )
    available_tonnes = (
        db.query(func.coalesce(func.sum(ResidueListing.available_quantity), 0.0))
        .filter(ResidueListing.availability_status.in_(["available", "limited", "reserved"]))
        .scalar()
        or 0.0
    )

    active_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status.in_(["requested", "pending_verification", "accepted", "pickup_scheduled", "in_transit"]))
        .scalar()
        or 0
    )
    completed_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status.in_(["delivered", "completed"]))
        .scalar()
        or 0
    )

    pending_pickups = (
        db.query(func.count(Pickup.id))
        .filter(Pickup.collection_status.in_(["scheduled", "en_route", "partially_collected"]))
        .scalar()
        or 0
    )
    completed_pickups = (
        db.query(func.count(Pickup.id))
        .filter(Pickup.collection_status.in_(["collected", "delivered"]))
        .scalar()
        or 0
    )

    pending_payments = (
        db.query(func.count(Payment.id))
        .filter(Payment.payment_status.in_(["pending", "processing"]))
        .scalar()
        or 0
    )
    pending_payments_amount = (
        db.query(func.coalesce(func.sum(Payment.total_amount), 0.0))
        .filter(Payment.payment_status.in_(["pending", "processing"]))
        .scalar()
        or 0.0
    )
    completed_txns = (
        db.query(func.count(Payment.id))
        .filter(Payment.payment_status == "successful")
        .scalar()
        or 0
    )
    completed_txns_amount = (
        db.query(func.coalesce(func.sum(Payment.total_amount), 0.0))
        .filter(Payment.payment_status == "successful")
        .scalar()
        or 0.0
    )

    total_calls = db.query(func.count(Call.id)).scalar() or 0
    successful_calls = (
        db.query(func.count(Call.id))
        .filter(Call.call_status.in_(["completed", "in_progress"]))
        .scalar()
        or 0
    )
    failed_calls = (
        db.query(func.count(Call.id))
        .filter(Call.call_status.in_(["failed", "no_answer", "provider_not_configured"]))
        .scalar()
        or 0
    )

    village_rows = (
        db.query(
            ResidueListing.village,
            ResidueListing.district,
            ResidueListing.state,
            func.count(ResidueListing.id).label("listing_count"),
            func.coalesce(func.sum(ResidueListing.available_quantity), 0.0).label("available_tonnes"),
        )
        .filter(ResidueListing.available_quantity > 0)
        .group_by(ResidueListing.village, ResidueListing.district, ResidueListing.state)
        .order_by(func.sum(ResidueListing.available_quantity).desc())
        .limit(50)
        .all()
    )

    return AdminAnalyticsResponse(
        total_registered_farmers=int(total_farmers),
        total_registered_industries=int(total_industries),
        total_registered_agents=int(total_agents),
        total_residue_listings=int(total_listings),
        pending_verification_listings=int(pending_verif),
        total_available_residue_tonnes=round(float(available_tonnes), 2),
        total_active_orders=int(active_orders),
        completed_orders=int(completed_orders),
        pending_pickups=int(pending_pickups),
        completed_pickups=int(completed_pickups),
        pending_payments=int(pending_payments),
        pending_payments_amount=round(float(pending_payments_amount), 2),
        completed_transactions=int(completed_txns),
        completed_transactions_amount=round(float(completed_txns_amount), 2),
        total_ai_calls=int(total_calls),
        successful_calls=int(successful_calls),
        failed_calls=int(failed_calls),
        village_wise_residue_availability=[
            VillageAvailabilityRow(
                village=r.village,
                district=r.district,
                state=r.state,
                listing_count=int(r.listing_count),
                available_tonnes=round(float(r.available_tonnes), 2),
            )
            for r in village_rows
        ],
        integrations={
            "storage": storage_status(),
            "telephony": telephony_status(),
            "voice_pipeline": pipeline_capabilities(),
            "payment_gateway": payment_gateway_status(),
        },
    )
