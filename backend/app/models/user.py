from datetime import datetime
from enum import Enum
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


class UserRole(str, Enum):
    FARMER = "farmer"
    INDUSTRY = "industry"
    AGENT = "agent"
    ADMIN = "admin"


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True, nullable=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default=UserRole.FARMER.value)
    preferred_language: Mapped[str] = mapped_column(String(20), nullable=False, default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    phone_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    phone_otp_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone_otp_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reset_token_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reset_token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    farmer_profile: Mapped[Optional["Farmer"]] = relationship(
        "Farmer",
        back_populates="user",
        uselist=False,
        foreign_keys="Farmer.user_id",
    )
    agent_profile: Mapped[Optional["Agent"]] = relationship(
        "Agent",
        back_populates="user",
        uselist=False,
    )
    industry_profile: Mapped[Optional["Industry"]] = relationship(
        "Industry",
        back_populates="user",
        uselist=False,
    )


class Agent(TimestampMixin, Base):
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    agent_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    district: Mapped[str] = mapped_column(String(100), index=True, nullable=False, default="")
    assigned_villages: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped["User"] = relationship("User", back_populates="agent_profile")
    registered_farmers: Mapped[list["Farmer"]] = relationship("Farmer", back_populates="registered_by_agent")


class Farmer(TimestampMixin, Base):
    __tablename__ = "farmers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    registered_by_agent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    district: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    village: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(20), nullable=False, default="hi")
    farm_location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    approximate_land_area_acres: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fpo_or_cooperative: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    has_smartphone: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verification_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="pending")
    verified_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    registration_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="farmer_profile", foreign_keys=[user_id])
    registered_by_agent: Mapped[Optional["Agent"]] = relationship("Agent", back_populates="registered_farmers")
    farmer_pass: Mapped[Optional["FarmerPass"]] = relationship(
        "FarmerPass", back_populates="farmer", uselist=False, cascade="all, delete-orphan"
    )
    residue_listings: Mapped[list["ResidueListing"]] = relationship(
        "ResidueListing", back_populates="farmer", cascade="all, delete-orphan"
    )


class FarmerPass(TimestampMixin, Base):
    __tablename__ = "farmer_passes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    pass_id: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), unique=True, nullable=False)
    qr_payload: Mapped[str] = mapped_column(Text, nullable=False)
    registration_status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    farmer: Mapped["Farmer"] = relationship("Farmer", back_populates="farmer_pass")


class Industry(TimestampMixin, Base):
    __tablename__ = "industries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    industry_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    industry_type: Mapped[str] = mapped_column(String(120), nullable=False, default="Bioenergy / Biomass")
    contact_person: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    district: Mapped[str] = mapped_column(String(100), index=True, nullable=False, default="")
    state: Mapped[str] = mapped_column(String(100), index=True, nullable=False, default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    required_residue_types: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    required_quantity_tonnes: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_requirements: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    max_moisture_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    preferred_collection_location: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped["User"] = relationship("User", back_populates="industry_profile")
    requirements: Mapped[list["IndustryRequirement"]] = relationship(
        "IndustryRequirement", back_populates="industry", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship("Order", back_populates="buyer")
