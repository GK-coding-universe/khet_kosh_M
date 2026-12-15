from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, utcnow


class IndustryRequirement(TimestampMixin, Base):
    __tablename__ = "industry_requirements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    industry_id: Mapped[int] = mapped_column(ForeignKey("industries.id", ondelete="CASCADE"), index=True, nullable=False)
    residue_type_id: Mapped[int] = mapped_column(ForeignKey("residue_types.id", ondelete="RESTRICT"), index=True, nullable=False)
    required_quantity_tonnes: Mapped[float] = mapped_column(Float, nullable=False)
    fulfilled_quantity_tonnes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_price_per_tonne: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_moisture_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    preferred_quality_grade: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    delivery_location: Mapped[str] = mapped_column(String(200), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="open")

    industry: Mapped["Industry"] = relationship("Industry", back_populates="requirements")
    residue_type: Mapped["ResidueType"] = relationship("ResidueType")


class Order(TimestampMixin, Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("industries.id", ondelete="RESTRICT"), index=True, nullable=False)
    requirement_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("industry_requirements.id", ondelete="SET NULL"), nullable=True
    )
    residue_type_id: Mapped[int] = mapped_column(ForeignKey("residue_types.id", ondelete="RESTRICT"), index=True, nullable=False)
    is_collective: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    total_quantity_tonnes: Mapped[float] = mapped_column(Float, nullable=False)
    agreed_price_per_tonne: Mapped[float] = mapped_column(Float, nullable=False)
    subtotal_amount: Mapped[float] = mapped_column(Float, nullable=False)
    transportation_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    service_commission: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    handling_charges: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_buyer_amount: Mapped[float] = mapped_column(Float, nullable=False)
    net_farmer_payout: Mapped[float] = mapped_column(Float, nullable=False)

    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False, default="requested")
    delivery_location: Mapped[str] = mapped_column(String(255), nullable=False)
    delivery_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payment_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="pending")
    status_history: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    buyer: Mapped["Industry"] = relationship("Industry", back_populates="orders")
    residue_type: Mapped["ResidueType"] = relationship("ResidueType")
    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )
    pickups: Mapped[list["Pickup"]] = relationship("Pickup", back_populates="order")
    payments: Mapped[list["Payment"]] = relationship("Payment", back_populates="order")


class OrderItem(TimestampMixin, Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True, nullable=False)
    listing_id: Mapped[int] = mapped_column(ForeignKey("residue_listings.id", ondelete="RESTRICT"), index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="RESTRICT"), index=True, nullable=False)
    quantity_tonnes: Mapped[float] = mapped_column(Float, nullable=False)
    agreed_rate_per_tonne: Mapped[float] = mapped_column(Float, nullable=False)
    gross_amount: Mapped[float] = mapped_column(Float, nullable=False)
    transport_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    commission_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    handling_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    net_farmer_amount: Mapped[float] = mapped_column(Float, nullable=False)

    order: Mapped["Order"] = relationship("Order", back_populates="items")
    listing: Mapped["ResidueListing"] = relationship("ResidueListing")
    farmer: Mapped["Farmer"] = relationship("Farmer")
