from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.utils.phone import normalize_phone


class OutboundCallRequest(BaseModel):
    farmer_id: Optional[int] = None
    phone_number: Optional[str] = None
    language: str = Field(default="hi", max_length=20)
    consent_obtained: bool = True
    recording_consent: bool = False

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_phone(v) if v else None


class InboundCallSessionRequest(BaseModel):
    phone_number: str
    language: str = Field(default="hi", max_length=20)
    consent_obtained: bool = True
    recording_consent: bool = False

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_phone(v)


class CallTurnRequest(BaseModel):
    speech_text: Optional[str] = None
    dtmf_digit: Optional[str] = Field(default=None, max_length=4)
    language: Optional[str] = Field(default=None, max_length=20)


class CallEscalateRequest(BaseModel):
    agent_id: Optional[int] = None
    note: Optional[str] = None


class CallReviewListingRequest(BaseModel):
    decision: Literal["approve", "reject"]
    quantity_tonnes: Optional[float] = Field(default=None, gt=0)
    verification_notes: Optional[str] = None


class CallCompleteRequest(BaseModel):
    call_status: Literal["completed", "failed", "no_answer"] = "completed"
    duration_seconds: int = Field(default=0, ge=0)
    call_outcome: Optional[str] = None
    recording_reference: Optional[str] = None


class CallTranscriptResponse(BaseModel):
    id: int
    speaker: str
    language: str
    utterance_text: str
    intent: Optional[str] = None
    confidence: Optional[float] = None
    sequence_number: int
    created_at: datetime

    model_config = {"from_attributes": True}


class CallResponse(BaseModel):
    id: int
    call_code: str
    provider_call_sid: Optional[str] = None
    farmer_id: Optional[int] = None
    farmer_name: Optional[str] = None
    phone_number: str
    direction: str
    language: str
    consent_obtained: bool
    recording_consent: bool
    recording_reference: Optional[str] = None
    call_status: str
    call_outcome: Optional[str] = None
    extracted_info: dict[str, Any]
    draft_listing_id: Optional[int] = None
    draft_listing_code: Optional[str] = None
    human_escalation_status: str
    escalated_to_agent_id: Optional[int] = None
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_seconds: int
    telephony_configured: bool = False
    provider_detail: Optional[str] = None
    transcripts: list[CallTranscriptResponse] = Field(default_factory=list)
