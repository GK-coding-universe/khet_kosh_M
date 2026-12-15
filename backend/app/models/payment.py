from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, utcnow


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    transaction_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="RESTRICT"), index=True, nullable=False)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("industries.id", ondelete="RESTRICT"), index=True, nullable=False)

    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    agreed_rate: Mapped[float] = mapped_column(Float, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False, default="bank_transfer")
    payment_reference: Mapped[Optional[str]] = mapped_column(String(120), index=True, nullable=True)
    gateway_provider: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    gateway_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    transaction_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="pending")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    order: Mapped["Order"] = relationship("Order", back_populates="payments")
    farmer: Mapped["Farmer"] = relationship("Farmer")
    buyer: Mapped["Industry"] = relationship("Industry")
