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


class ResidueType(TimestampMixin, Base):
    __tablename__ = "residue_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    emoji: Mapped[str] = mapped_column(String(16), nullable=False, default="🌾")
    accent_color: Mapped[str] = mapped_column(String(20), nullable=False, default="#d9b25f")
    base_price_per_tonne: Mapped[float] = mapped_column(Float, nullable=False)
    default_moisture_percent: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    common_uses: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    listings: Mapped[list["ResidueListing"]] = relationship("ResidueListing", back_populates="residue_type")


class ResidueListing(TimestampMixin, Base):
    __tablename__ = "residue_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    listing_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), index=True, nullable=False)
    residue_type_id: Mapped[int] = mapped_column(ForeignKey("residue_types.id", ondelete="RESTRICT"), index=True, nullable=False)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    source_channel: Mapped[str] = mapped_column(String(30), nullable=False, default="web")

    total_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    available_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="tonnes")
    moisture_percent: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    quality_grade: Mapped[str] = mapped_column(String(30), nullable=False, default="standard")
    quality_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    harvest_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    storage_condition: Mapped[str] = mapped_column(String(120), nullable=False, default="Open field stacked")

    village: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    district: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(100), index=True, nullable=False, default="")
    pickup_location: Mapped[str] = mapped_column(String(255), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    image_urls: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    ai_identified_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ai_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ai_analysis_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    availability_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="available")
    estimated_price_per_tonne: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_total_price: Mapped[float] = mapped_column(Float, nullable=False)

    verification_status: Mapped[str] = mapped_column(
        String(40), index=True, nullable=False, default="pending_verification"
    )
    verified_by_agent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    farmer: Mapped["Farmer"] = relationship("Farmer", back_populates="residue_listings")
    residue_type: Mapped["ResidueType"] = relationship("ResidueType", back_populates="listings")
