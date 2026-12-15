from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth.security import (
    create_access_token,
    generate_otp_code,
    get_current_active_user,
    get_current_user_optional,
    hash_password,
    hash_token,
    verify_password,
)
from app.config import get_settings
from app.database import get_db
from app.integrations.sms import send_sms
from app.models.user import Agent, Farmer, Industry, User, UserRole
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    PasswordResetConfirmPayload,
    PasswordResetRequestPayload,
    RegisterRequest,
    RequestOtpPayload,
    UpdateUserMeRequest,
    UserProfileResponse,
    VerifyOtpPayload,
)
from app.services.farmer_pass import ensure_farmer_pass
from app.services.notifications import notify_user_and_sms
from app.utils.geo import resolve_coordinates
from app.utils.phone import normalize_phone

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_user_profile(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=user.role,
        preferred_language=user.preferred_language,
        is_active=user.is_active,
        phone_verified=user.phone_verified,
        created_at=user.created_at,
        farmer_id=user.farmer_profile.id if user.farmer_profile else None,
        farmer_pass_id=(
            user.farmer_profile.farmer_pass.pass_id
            if user.farmer_profile and user.farmer_profile.farmer_pass
            else None
        ),
        agent_id=user.agent_profile.id if user.agent_profile else None,
        industry_id=user.industry_profile.id if user.industry_profile else None,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    caller: User | None = Depends(get_current_user_optional),
):
    if payload.role == UserRole.ADMIN.value:
        existing_admin = db.query(User).filter(User.role == UserRole.ADMIN.value).first()
        if existing_admin and (not caller or caller.role != UserRole.ADMIN.value):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an existing administrator can create another administrator account.",
            )

    if db.query(User).filter(User.phone == payload.phone).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this phone number already exists.",
        )
    if payload.email and db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        preferred_language=payload.preferred_language,
        is_active=True,
        phone_verified=False,
    )
    db.add(user)
    db.flush()

    if payload.role == UserRole.FARMER.value:
        lat, lon = resolve_coordinates(None, None, payload.district, payload.farm_location)
        farmer = Farmer(
            user_id=user.id,
            full_name=payload.full_name.strip(),
            phone=payload.phone,
            state=payload.state or "Maharashtra",
            district=payload.district or "Nashik",
            village=payload.village or "Sample Village",
            preferred_language=payload.preferred_language,
            farm_location=payload.farm_location or f"{payload.village or ''}, {payload.district or ''}".strip(", "),
            latitude=lat,
            longitude=lon,
            approximate_land_area_acres=payload.approximate_land_area_acres,
            fpo_or_cooperative=payload.fpo_or_cooperative,
            has_smartphone=payload.has_smartphone,
            verification_status="pending",
        )
        db.add(farmer)
        db.flush()
        fp = ensure_farmer_pass(db, farmer, status="active")
        notify_user_and_sms(
            db,
            event_type="farmer_registered",
            title="Welcome to KhetKosh",
            message=f"Registration successful! Your Farmer Pass ID is {fp.pass_id}.",
            user_id=user.id,
            farmer_id=farmer.id,
            phone=farmer.phone,
            metadata={"pass_id": fp.pass_id},
        )
    elif payload.role == UserRole.INDUSTRY.value:
        loc = payload.industry_location or payload.district or "Maharashtra"
        lat, lon = resolve_coordinates(None, None, payload.district, loc)
        industry = Industry(
            user_id=user.id,
            industry_name=payload.industry_name or f"{payload.full_name.strip()} Bioenergy",
            industry_type=payload.industry_type or "Bioenergy / Biomass",
            contact_person=payload.full_name.strip(),
            phone=payload.phone,
            email=payload.email,
            location=loc,
            district=payload.district or "",
            state=payload.state or "",
            latitude=lat,
            longitude=lon,
        )
        db.add(industry)
        db.flush()
        notify_user_and_sms(
            db,
            event_type="industry_registered",
            title="Industry Account Created",
            message=f"Welcome {industry.industry_name} to KhetKosh Marketplace.",
            user_id=user.id,
            phone=industry.phone,
        )
    elif payload.role == UserRole.AGENT.value:
        agent_code = f"KK-AGT-{user.id:04d}"
        agent = Agent(
            user_id=user.id,
            agent_code=agent_code,
            full_name=payload.full_name.strip(),
            phone=payload.phone,
            state=payload.state or "",
            district=payload.district or "",
            assigned_villages=payload.assigned_villages or payload.village or "",
            is_verified=True,
        )
        db.add(agent)
        db.flush()

    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role)
    return AuthTokenResponse(access_token=token, user=_build_user_profile(user))


@router.post("/login", response_model=AuthTokenResponse)
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    user = None
    if "@" in ident:
        user = db.query(User).filter(User.email == ident).first()
    else:
        try:
            phone = normalize_phone(ident)
            user = db.query(User).filter(User.phone == phone).first()
        except ValueError:
            user = db.query(User).filter(or_(User.phone == ident, User.email == ident)).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone/email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.role)
    return AuthTokenResponse(access_token=token, user=_build_user_profile(user))


@router.post("/logout")
def logout_user(current_user: User = Depends(get_current_active_user)):
    return {"message": f"Logged out user {current_user.phone}. Discard client JWT token."}


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_active_user)):
    return _build_user_profile(current_user)


@router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: UpdateUserMeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if payload.email and payload.email != current_user.email:
        if db.query(User).filter(User.email == payload.email, User.id != current_user.id).first():
            raise HTTPException(status_code=409, detail="Email already in use.")
        current_user.email = payload.email
    if payload.full_name:
        current_user.full_name = payload.full_name.strip()
    if payload.preferred_language:
        current_user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(current_user)
    return _build_user_profile(current_user)


@router.post("/request-phone-otp")
def request_phone_otp(
    payload: RequestOtpPayload,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
):
    settings = get_settings()
    target_phone = payload.phone or (current_user.phone if current_user else None)
    if not target_phone:
        raise HTTPException(status_code=400, detail="Phone number is required.")

    user = db.query(User).filter(User.phone == target_phone).first()
    if not user:
        raise HTTPException(status_code=404, detail="No user found with this phone number.")

    otp = generate_otp_code()
    user.phone_otp_hash = hash_token(otp)
    user.phone_otp_expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)
    db.commit()

    sms_res = send_sms(user.phone, f"Your KhetKosh verification OTP is {otp}. Valid for {settings.OTP_EXPIRE_MINUTES} minutes.")
    response = {
        "message": "OTP generated.",
        "phone": user.phone,
        "delivery_status": sms_res.status,
        "sms_provider": sms_res.provider,
    }
    if settings.DEBUG and sms_res.status == "provider_not_configured":
        response["dev_otp_preview"] = otp
        response["note"] = "SMS provider not configured; returning dev_otp_preview because DEBUG=true."
    return response


@router.post("/verify-phone-otp")
def verify_phone_otp(
    payload: VerifyOtpPayload,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
):
    target_phone = payload.phone or (current_user.phone if current_user else None)
    if not target_phone:
        raise HTTPException(status_code=400, detail="Phone number is required.")

    user = db.query(User).filter(User.phone == target_phone).first()
    if not user or not user.phone_otp_hash or not user.phone_otp_expires_at:
        raise HTTPException(status_code=400, detail="No active OTP request found.")

    exp = user.phone_otp_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        raise HTTPException(status_code=400, detail="OTP has expired. Request a new OTP.")

    if hash_token(payload.otp) != user.phone_otp_hash:
        raise HTTPException(status_code=400, detail="Invalid OTP code.")

    user.phone_verified = True
    user.phone_otp_hash = None
    user.phone_otp_expires_at = None
    db.commit()
    return {"message": "Phone number verified successfully.", "phone_verified": True}


@router.post("/request-password-reset")
def request_password_reset(payload: PasswordResetRequestPayload, db: Session = Depends(get_db)):
    settings = get_settings()
    ident = payload.identifier.strip()
    user = None
    if "@" in ident:
        user = db.query(User).filter(User.email == ident).first()
    else:
        try:
            user = db.query(User).filter(User.phone == normalize_phone(ident)).first()
        except ValueError:
            user = None

    if not user:
        return {"message": "If an account exists, a password reset token has been issued."}

    raw_token = secrets.token_urlsafe(12)
    user.reset_token_hash = hash_token(raw_token)
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    db.commit()

    sms_res = send_sms(user.phone, f"KhetKosh password reset code: {raw_token}")
    resp = {
        "message": "If an account exists, a password reset token has been issued.",
        "delivery_status": sms_res.status,
    }
    if settings.DEBUG and sms_res.status == "provider_not_configured":
        resp["dev_reset_token"] = raw_token
    return resp


@router.post("/reset-password")
def reset_password(payload: PasswordResetConfirmPayload, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    user = None
    if "@" in ident:
        user = db.query(User).filter(User.email == ident).first()
    else:
        try:
            user = db.query(User).filter(User.phone == normalize_phone(ident)).first()
        except ValueError:
            user = None

    if not user or not user.reset_token_hash or not user.reset_token_expires_at:
        raise HTTPException(status_code=400, detail="Invalid or expired reset request.")

    exp = user.reset_token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        raise HTTPException(status_code=400, detail="Reset token has expired.")

    if hash_token(payload.reset_token) != user.reset_token_hash:
        raise HTTPException(status_code=400, detail="Invalid reset token.")

    user.password_hash = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    db.commit()
    return {"message": "Password reset successfully."}
