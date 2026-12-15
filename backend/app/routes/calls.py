from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.ai_agent.engine import build_greeting, get_lang_pack
from app.ai_agent.voice_pipeline import pipeline_capabilities, run_nlu_and_reply
from app.auth.security import get_current_active_user, require_roles
from app.config import get_settings
from app.database import get_db
from app.integrations.telephony import build_twiml_gather, initiate_outbound_call, telephony_status
from app.models.calling import Call, CallTranscript
from app.models.marketplace import Order, OrderItem
from app.models.residue import ResidueListing, ResidueType
from app.models.user import Agent, Farmer, User, UserRole
from app.schemas.call import (
    CallCompleteRequest,
    CallEscalateRequest,
    CallResponse,
    CallReviewListingRequest,
    CallTranscriptResponse,
    CallTurnRequest,
    InboundCallSessionRequest,
    OutboundCallRequest,
)
from app.services.notifications import notify_user_and_sms
from app.services.pricing import calculate_transparent_pricing
from app.utils.phone import normalize_phone

router = APIRouter(prefix="/calls", tags=["AI Calling Agent"])


def _to_call_response(call: Call, *, telephony_configured: Optional[bool] = None, detail: Optional[str] = None) -> CallResponse:
    t_status = telephony_status()
    return CallResponse(
        id=call.id,
        call_code=call.call_code,
        provider_call_sid=call.provider_call_sid,
        farmer_id=call.farmer_id,
        farmer_name=call.farmer.full_name if call.farmer else None,
        phone_number=call.phone_number,
        direction=call.direction,
        language=call.language,
        consent_obtained=call.consent_obtained,
        recording_consent=call.recording_consent,
        recording_reference=call.recording_reference,
        call_status=call.call_status,
        call_outcome=call.call_outcome,
        extracted_info=call.extracted_info or {},
        draft_listing_id=call.draft_listing_id,
        draft_listing_code=call.draft_listing.listing_code if call.draft_listing else None,
        human_escalation_status=call.human_escalation_status,
        escalated_to_agent_id=call.escalated_to_agent_id,
        start_time=call.start_time,
        end_time=call.end_time,
        duration_seconds=call.duration_seconds,
        telephony_configured=t_status["configured"] if telephony_configured is None else telephony_configured,
        provider_detail=detail,
        transcripts=[CallTranscriptResponse.model_validate(t) for t in call.transcripts],
    )


def _append_transcript(
    db: Session,
    call: Call,
    *,
    speaker: str,
    text: str,
    language: str,
    intent: Optional[str] = None,
    confidence: Optional[float] = None,
) -> CallTranscript:
    seq = len(call.transcripts) + 1
    tr = CallTranscript(
        call_id=call.id,
        speaker=speaker,
        language=language,
        utterance_text=text,
        intent=intent,
        confidence=confidence,
        sequence_number=seq,
    )
    db.add(tr)
    db.flush()
    return tr


def _get_rates_summary(db: Session, language: str) -> str:
    rts = db.query(ResidueType).filter(ResidueType.is_active == True).limit(4).all()  # noqa: E712
    if not rts:
        return "Paddy Straw Rs 1800/t"
    return ", ".join(f"{r.name}: Rs {int(r.base_price_per_tonne)}/tonne" for r in rts)


def _get_farmer_status_summary(db: Session, farmer: Optional[Farmer]) -> str:
    if not farmer:
        return "You are not yet registered. Press 1 or tell a village agent your name and village."
    item = (
        db.query(OrderItem)
        .filter(OrderItem.farmer_id == farmer.id)
        .order_by(OrderItem.id.desc())
        .first()
    )
    if not item:
        count = db.query(ResidueListing).filter(ResidueListing.farmer_id == farmer.id).count()
        return f"Farmer Pass {farmer.farmer_pass.pass_id if farmer.farmer_pass else 'Active'}. Active listings: {count}. No orders yet."
    order = item.order
    return f"Latest Order {order.order_code}: status {order.status}, payment {order.payment_status}."


@router.get("/provider-status")
def get_calling_provider_status():
    return {
        "telephony": telephony_status(),
        "voice_pipeline": pipeline_capabilities(),
    }


@router.post("/outbound", response_model=CallResponse, status_code=status.HTTP_201_CREATED)
def initiate_outbound(
    payload: OutboundCallRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    if not payload.consent_obtained:
        raise HTTPException(
            status_code=400,
            detail="Farmer consent (consent_obtained=true) is required before initiating an automated call.",
        )

    farmer = None
    if payload.farmer_id:
        farmer = db.query(Farmer).filter(Farmer.id == payload.farmer_id).first()
        if not farmer:
            raise HTTPException(status_code=404, detail="Farmer not found.")
        phone = farmer.phone
    elif payload.phone_number:
        phone = payload.phone_number
        farmer = db.query(Farmer).filter(Farmer.phone == phone).first()
    else:
        raise HTTPException(status_code=400, detail="Provide either farmer_id or phone_number.")

    call_code = f"KK-CALL-{uuid.uuid4().hex[:6].upper()}"
    settings = get_settings()
    webhook_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/calls/webhooks/twilio/inbound?call_code={call_code}"
    dispatch = initiate_outbound_call(to_phone=phone, call_code=call_code, webhook_url=webhook_url)

    lang = payload.language or (farmer.preferred_language if farmer else "hi")
    call = Call(
        call_code=call_code,
        provider_call_sid=dispatch.provider_call_sid,
        farmer_id=farmer.id if farmer else None,
        initiated_by_user_id=current_user.id,
        phone_number=phone,
        direction="outbound",
        language=lang,
        consent_obtained=payload.consent_obtained,
        recording_consent=payload.recording_consent,
        call_status=dispatch.call_status,
        call_outcome="awaiting_farmer_response" if dispatch.dispatched else "telephony_not_configured",
        extracted_info={},
    )
    db.add(call)
    db.flush()

    greeting = build_greeting(lang, farmer.full_name if farmer else None)
    _append_transcript(db, call, speaker="ai", text=greeting, language=lang, intent="greeting")
    db.commit()
    db.refresh(call)
    return _to_call_response(call, telephony_configured=dispatch.configured, detail=dispatch.detail)


@router.post("/inbound/session", response_model=CallResponse, status_code=status.HTTP_201_CREATED)
def start_inbound_session(
    payload: InboundCallSessionRequest,
    db: Session = Depends(get_db),
):
    """Start an inbound voice/IVR session (used by inbound webhooks or interactive voice console)."""
    farmer = db.query(Farmer).filter(Farmer.phone == payload.phone_number).first()
    lang = payload.language or (farmer.preferred_language if farmer else "hi")
    call = Call(
        call_code=f"KK-INB-{uuid.uuid4().hex[:6].upper()}",
        farmer_id=farmer.id if farmer else None,
        phone_number=payload.phone_number,
        direction="inbound",
        language=lang,
        consent_obtained=payload.consent_obtained,
        recording_consent=payload.recording_consent,
        call_status="in_progress",
        call_outcome="inbound_connected",
        extracted_info={"farmer_identified": bool(farmer)},
    )
    db.add(call)
    db.flush()

    greeting = build_greeting(lang, farmer.full_name if farmer else None)
    _append_transcript(db, call, speaker="ai", text=greeting, language=lang, intent="greeting")
    db.commit()
    db.refresh(call)
    return _to_call_response(call)


@router.post("/{call_id}/turn")
async def process_call_turn(
    call_id: int,
    payload: CallTurnRequest,
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")

    lang = payload.language or call.language or "hi"
    call.language = lang
    if call.call_status in {"queued", "ringing", "provider_not_configured"}:
        call.call_status = "in_progress"

    utterance = (payload.speech_text or "").strip()
    dtmf = (payload.dtmf_digit or "").strip()

    # Map DTMF keypad options cleanly to natural language intents
    if not utterance and dtmf:
        dtmf_map = {
            "1": "I want to register as a farmer",
            "2": "I want to list crop residue",
            "3": "What are today's residue prices?",
            "4": "Connect me to a human village agent",
        }
        utterance = dtmf_map.get(dtmf, f"Keypad {dtmf}")

    if not utterance:
        raise HTTPException(status_code=400, detail="Either speech_text or dtmf_digit is required.")

    _append_transcript(db, call, speaker="farmer", text=utterance, language=lang)

    rates_summary = _get_rates_summary(db, lang)
    status_summary = _get_farmer_status_summary(db, call.farmer)
    nlu = await run_nlu_and_reply(
        utterance=utterance,
        language=lang,
        extracted_so_far=call.extracted_info or {},
        rates_summary=rates_summary,
        status_summary=status_summary,
    )

    extracted = nlu["extracted"]
    call.extracted_info = extracted
    ai_reply = nlu["reply_text"]

    # Create draft residue listing once required entities are captured
    if nlu["ready_for_draft"] and not call.draft_listing_id:
        rt = (
            db.query(ResidueType)
            .filter(ResidueType.name.ilike(extracted["residue_type"]))
            .first()
        )
        if not call.farmer:
            # Prompt for registration or agent callback if unregistered phone
            ai_reply = (
                "I captured your residue details, and a village agent will register your phone number and confirm the listing."
                if lang == "en"
                else "मैंने आपके अवशेष की जानकारी नोट कर ली है, ग्राम एजेंट आपका पंजीकरण करके लिस्टिंग की पुष्टि करेंगे।"
            )
            call.call_outcome = "unregistered_farmer_needs_agent"
            call.human_escalation_status = "requested"
        elif rt:
            qty = float(extracted["quantity"])
            pricing = calculate_transparent_pricing(
                base_price_per_tonne=rt.base_price_per_tonne,
                quantity=qty,
                unit="tonnes",
                quality_grade="standard",
            )
            village = extracted.get("location") or call.farmer.village
            listing = ResidueListing(
                listing_code=f"KK-AI-{uuid.uuid4().hex[:6].upper()}",
                farmer_id=call.farmer.id,
                residue_type_id=rt.id,
                source_channel="ai_call",
                total_quantity=qty,
                available_quantity=qty,
                quantity_unit="tonnes",
                moisture_percent=rt.default_moisture_percent,
                quality_grade="standard",
                storage_condition="Reported via AI Call",
                village=village,
                district=call.farmer.district,
                state=call.farmer.state,
                pickup_location=call.farmer.farm_location or f"{village}, {call.farmer.district}",
                latitude=call.farmer.latitude,
                longitude=call.farmer.longitude,
                availability_status="draft",
                estimated_price_per_tonne=pricing.effective_rate_per_tonne,
                estimated_total_price=pricing.gross_value,
                verification_status="pending_verification",
            )
            db.add(listing)
            db.flush()
            call.draft_listing_id = listing.id
            call.call_outcome = "draft_listing_created"
            call.call_status = "completed"
            call.end_time = datetime.now(timezone.utc)
            pack = get_lang_pack(lang)
            ai_reply = pack["draft_created"].format(
                quantity=qty, residue_type=rt.name, listing_code=listing.listing_code
            )
            notify_user_and_sms(
                db,
                event_type="ai_call_draft_listing",
                title="AI Call Draft Listing Created",
                message=f"AI Call {call.call_code} created draft listing {listing.listing_code} ({qty} t {rt.name}) pending verification.",
                user_id=call.farmer.user_id,
                farmer_id=call.farmer.id,
                phone=call.farmer.phone,
                metadata={"call_id": call.id, "listing_id": listing.id},
            )
    elif nlu["ready_for_draft"] and call.draft_listing_id:
        pack = get_lang_pack(lang)
        ai_reply = pack["draft_created"].format(
            quantity=extracted.get("quantity"),
            residue_type=extracted.get("residue_type"),
            listing_code=call.draft_listing.listing_code if call.draft_listing else "DRAFT",
        )

    if nlu["escalate"]:
        call.human_escalation_status = "requested"
        call.call_status = "escalated"
        call.call_outcome = "escalated_to_human_agent"

    _append_transcript(db, call, speaker="ai", text=ai_reply, language=lang, intent=nlu["intent"])
    db.commit()
    db.refresh(call)
    return {
        "ai_reply": ai_reply,
        "intent": nlu["intent"],
        "extracted_info": call.extracted_info,
        "draft_listing_id": call.draft_listing_id,
        "call": _to_call_response(call),
    }


@router.post("/{call_id}/escalate", response_model=CallResponse)
def escalate_call(
    call_id: int,
    payload: CallEscalateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")

    agent_id = payload.agent_id or (current_user.agent_profile.id if current_user.agent_profile else None)
    if payload.agent_id:
        ag = db.query(Agent).filter(Agent.id == payload.agent_id).first()
        if not ag:
            raise HTTPException(status_code=404, detail="Target agent not found.")

    call.human_escalation_status = "assigned" if agent_id else "requested"
    call.escalated_to_agent_id = agent_id
    call.call_status = "escalated"
    call.call_outcome = "transferred_to_human_agent"
    _append_transcript(
        db,
        call,
        speaker="system",
        text=payload.note or "Call transferred to human village agent.",
        language=call.language,
        intent="escalation",
    )
    db.commit()
    db.refresh(call)
    return _to_call_response(call)


@router.post("/{call_id}/review-listing")
def review_ai_draft_listing(
    call_id: int,
    payload: CallReviewListingRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call or not call.draft_listing:
        raise HTTPException(status_code=404, detail="No AI-generated draft listing found for this call.")

    listing = call.draft_listing
    if payload.quantity_tonnes is not None:
        listing.total_quantity = payload.quantity_tonnes
        listing.available_quantity = payload.quantity_tonnes
    if payload.verification_notes:
        listing.verification_notes = payload.verification_notes

    listing.verified_by_agent_id = current_user.agent_profile.id if current_user.agent_profile else None
    listing.verified_at = datetime.now(timezone.utc)

    if payload.decision == "approve":
        listing.verification_status = "verified"
        listing.availability_status = "available"
        call.call_outcome = "draft_listing_verified"
    else:
        listing.verification_status = "rejected"
        listing.availability_status = "draft"
        call.call_outcome = "draft_listing_rejected"

    db.commit()
    return {
        "call_id": call.id,
        "listing_id": listing.id,
        "listing_code": listing.listing_code,
        "verification_status": listing.verification_status,
        "availability_status": listing.availability_status,
    }


@router.post("/{call_id}/complete", response_model=CallResponse)
def complete_call(
    call_id: int,
    payload: CallCompleteRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value)),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")

    call.call_status = payload.call_status
    call.duration_seconds = payload.duration_seconds
    call.end_time = datetime.now(timezone.utc)
    if payload.call_outcome:
        call.call_outcome = payload.call_outcome
    if payload.recording_reference:
        if not call.recording_consent:
            raise HTTPException(
                status_code=400,
                detail="Cannot attach recording_reference when recording_consent is false.",
            )
        call.recording_reference = payload.recording_reference
    db.commit()
    db.refresh(call)
    return _to_call_response(call)


@router.get("", response_model=list[CallResponse])
def list_calls(
    call_status: Optional[str] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value, UserRole.FARMER.value)),
):
    query = db.query(Call)
    if current_user.role == UserRole.FARMER.value:
        if not current_user.farmer_profile:
            return []
        query = query.filter(Call.farmer_id == current_user.farmer_profile.id)
    if call_status:
        query = query.filter(Call.call_status == call_status)
    if direction:
        query = query.filter(Call.direction == direction)
    calls = query.order_by(Call.id.desc()).limit(200).all()
    return [_to_call_response(c) for c in calls]


@router.get("/{call_id}", response_model=CallResponse)
def get_call(
    call_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value, UserRole.ADMIN.value, UserRole.FARMER.value)),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    if current_user.role == UserRole.FARMER.value and (
        not current_user.farmer_profile or call.farmer_id != current_user.farmer_profile.id
    ):
        raise HTTPException(status_code=403, detail="Forbidden.")
    return _to_call_response(call)


# ---------------- TELEPHONY PROVIDER WEBHOOKS (TWILIO / EXOTEL) ----------------

@router.post("/webhooks/twilio/inbound")
def twilio_inbound_webhook(
    CallSid: str = Form(default=""),
    From: str = Form(default=""),
    call_code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Twilio Voice webhook: identifies caller, creates/loads Call, returns TwiML <Gather>."""
    settings = get_settings()
    phone = From
    try:
        phone = normalize_phone(From)
    except ValueError:
        pass

    farmer = db.query(Farmer).filter(Farmer.phone == phone).first() if phone else None
    call = None
    if call_code:
        call = db.query(Call).filter(Call.call_code == call_code).first()
    if not call and CallSid:
        call = db.query(Call).filter(Call.provider_call_sid == CallSid).first()
    if not call:
        lang = farmer.preferred_language if farmer else "hi"
        call = Call(
            call_code=f"KK-TW-{uuid.uuid4().hex[:6].upper()}",
            provider_call_sid=CallSid or None,
            farmer_id=farmer.id if farmer else None,
            phone_number=phone or "unknown",
            direction="inbound",
            language=lang,
            consent_obtained=True,
            recording_consent=False,
            call_status="in_progress",
            extracted_info={"farmer_identified": bool(farmer)},
        )
        db.add(call)
        db.flush()

    greeting = build_greeting(call.language, farmer.full_name if farmer else None)
    _append_transcript(db, call, speaker="ai", text=greeting, language=call.language, intent="greeting")
    db.commit()

    gather_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/calls/webhooks/twilio/gather?call_id={call.id}"
    twiml = build_twiml_gather(greeting, gather_url, call.language)
    return Response(content=twiml, media_type="application/xml")


@router.post("/webhooks/twilio/gather")
async def twilio_gather_webhook(
    call_id: int = Query(...),
    SpeechResult: str = Form(default=""),
    Digits: str = Form(default=""),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        return Response(
            content='<?xml version="1.0" encoding="UTF-8"?><Response><Say>Call session not found.</Say></Response>',
            media_type="application/xml",
        )
    turn_res = await process_call_turn(
        call_id=call.id,
        payload=CallTurnRequest(speech_text=SpeechResult or None, dtmf_digit=Digits or None),
        db=db,
    )
    settings = get_settings()
    gather_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/calls/webhooks/twilio/gather?call_id={call.id}"
    twiml = build_twiml_gather(turn_res["ai_reply"], gather_url, call.language)
    return Response(content=twiml, media_type="application/xml")
