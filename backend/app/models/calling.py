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


class Call(TimestampMixin, Base):
    __tablename__ = "calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    call_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    provider_call_sid: Mapped[Optional[str]] = mapped_column(String(120), unique=True, index=True, nullable=True)
    farmer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("farmers.id", ondelete="SET NULL"), index=True, nullable=True)
    initiated_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    phone_number: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    direction: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # outbound | inbound
    language: Mapped[str] = mapped_column(String(20), nullable=False, default="hi")
    consent_obtained: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recording_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recording_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    call_status: Mapped[str] = mapped_column(String(30), index=True, nullable=False, default="queued")
    call_outcome: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    extracted_info: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    draft_listing_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("residue_listings.id", ondelete="SET NULL"), nullable=True
    )

    human_escalation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="none")
    escalated_to_agent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )

    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    farmer: Mapped[Optional["Farmer"]] = relationship("Farmer")
    draft_listing: Mapped[Optional["ResidueListing"]] = relationship("ResidueListing")
    transcripts: Mapped[list["CallTranscript"]] = relationship(
        "CallTranscript", back_populates="call", cascade="all, delete-orphan", order_by="CallTranscript.sequence_number"
    )


class CallTranscript(TimestampMixin, Base):
    __tablename__ = "call_transcripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    call_id: Mapped[int] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"), index=True, nullable=False)
    speaker: Mapped[str] = mapped_column(String(20), nullable=False)  # ai | farmer | agent | system
    language: Mapped[str] = mapped_column(String(20), nullable=False, default="hi")
    utterance_text: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    call: Mapped["Call"] = relationship("Call", back_populates="transcripts")
