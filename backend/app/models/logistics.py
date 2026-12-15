from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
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
from app.models.base import TimestampMixin


class Vehicle(TimestampMixin, Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    registration_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(60), nullable=False)
    capacity_tonnes: Mapped[float] = mapped_column(Float, nullable=False)
    driver_name: Mapped[str] = mapped_column(String(120), nullable=False)
    driver_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    base_location: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    pickups: Mapped[list["Pickup"]] = relationship("Pickup", back_populates="vehicle")


class Pickup(TimestampMixin, Base):
    __tablename__ = "pickups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    pickup_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True, nullable=False)
    vehicle_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True)
    assigned_agent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)

    collection_location: Mapped[str] = mapped_column(String(255), nullable=False)
    route_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_collective_pickup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    farmer_stops: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    scheduled_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    scheduled_slot: Mapped[str] = mapped_column(String(30), nullable=False, default="Morning")
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    collection_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False, default="scheduled")
    quantity_collected_tonnes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_transport_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    order: Mapped["Order"] = relationship("Order", back_populates="pickups")
    vehicle: Mapped[Optional["Vehicle"]] = relationship("Vehicle", back_populates="pickups")
    assigned_agent: Mapped[Optional["Agent"]] = relationship("Agent")
