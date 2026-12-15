from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.config import get_settings
from app.database import get_db
from app.integrations.payment_gateway import payment_gateway_status, verify_payment_confirmation
from app.models.payment import Payment
from app.models.user import User, UserRole
from app.schemas.payment import PaymentResponse, PaymentStatusUpdateRequest
from app.services.notifications import notify_user_and_sms

router = APIRouter(prefix="/payments", tags=["Payments & Transactions"])


def _to_payment_response(p: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=p.id,
        transaction_code=p.transaction_code,
        order_id=p.order_id,
        order_code=p.order.order_code if p.order else None,
        farmer_id=p.farmer_id,
        farmer_name=p.farmer.full_name if p.farmer else None,
        buyer_id=p.buyer_id,
        buyer_name=p.buyer.industry_name if p.buyer else None,
        total_amount=p.total_amount,
        agreed_rate=p.agreed_rate,
        payment_method=p.payment_method,
        payment_reference=p.payment_reference,
        gateway_provider=p.gateway_provider,
        gateway_verified=p.gateway_verified,
        transaction_date=p.transaction_date,
        payment_status=p.payment_status,
        notes=p.notes,
    )


@router.get("/gateway-status")
def get_gateway_status(_user: User = Depends(get_current_active_user)):
    return payment_gateway_status()


@router.get("", response_model=list[PaymentResponse])
def list_payments(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    query = db.query(Payment)
    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile:
            return []
        query = query.filter(Payment.farmer_id == current_user.farmer_profile.id)
    elif current_user.role == UserRole.INDUSTRY.value:
        if not current_user.industry_profile:
            return []
        query = query.filter(Payment.buyer_id == current_user.industry_profile.id)
    elif current_user.role not in {UserRole.AGENT.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Forbidden.")

    if status_filter:
        query = query.filter(Payment.payment_status == status_filter)
    payments = query.order_by(Payment.id.desc()).limit(200).all()
    return [_to_payment_response(p) for p in payments]


@router.patch("/{payment_id}/status", response_model=PaymentResponse)
def update_payment_status(
    payment_id: int,
    payload: PaymentStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN.value)),
):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment transaction not found.")

    settings = get_settings()
    if payload.payment_status == "successful":
        ref = payload.payment_reference or payment.payment_reference
        ok, reason = verify_payment_confirmation(
            payment_reference=ref,
            verified_confirmation=payload.verified_confirmation,
            gateway_signature=payload.gateway_signature,
            gateway_order_id=payload.gateway_order_id,
        )
        if not ok:
            raise HTTPException(status_code=400, detail=reason)
        payment.gateway_verified = True
        payment.gateway_provider = settings.PAYMENT_GATEWAY
        payment.payment_reference = ref

    elif payload.payment_reference:
        payment.payment_reference = payload.payment_reference

    if payload.payment_method:
        payment.payment_method = payload.payment_method
    if payload.notes:
        payment.notes = payload.notes

    payment.payment_status = payload.payment_status
    payment.transaction_date = datetime.now(timezone.utc)

    # Sync parent Order.payment_status
    order = payment.order
    all_statuses = {p.payment_status for p in order.payments}
    if all_statuses == {"successful"}:
        order.payment_status = "successful"
        if order.status == "delivered":
            order.status = "completed"
    elif "processing" in all_statuses:
        order.payment_status = "processing"
    elif "refunded" in all_statuses and all_statuses == {"refunded"}:
        order.payment_status = "refunded"
    elif "failed" in all_statuses and all_statuses == {"failed"}:
        order.payment_status = "failed"

    if payload.payment_status == "successful":
        notify_user_and_sms(
            db,
            event_type="payment_confirmed",
            title="Payment Confirmed",
            message=f"Payment {payment.transaction_code} of Rs {payment.total_amount:,.2f} is confirmed (Ref: {payment.payment_reference}).",
            user_id=payment.farmer.user_id,
            farmer_id=payment.farmer_id,
            phone=payment.farmer.phone,
            metadata={"transaction_code": payment.transaction_code, "order_id": payment.order_id},
        )

    db.commit()
    db.refresh(payment)
    return _to_payment_response(payment)
