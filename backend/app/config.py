from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent  # khetkosh/backend
PROJECT_ROOT = BASE_DIR.parent  # khetkosh/


class Settings(BaseSettings):
    """Centralized, environment-driven application settings."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "KhetKosh API"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api"
    PUBLIC_BASE_URL: str = "http://127.0.0.1:8000"
    CORS_ORIGINS: str = (
        "http://127.0.0.1:8000,http://localhost:8000,"
        "http://127.0.0.1:5500,http://localhost:5500,http://localhost:3000"
    )

    # Security & JWT
    SECRET_KEY: str = "khetkosh-dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    OTP_EXPIRE_MINUTES: int = 10

    # Database (Supabase PostgreSQL preferred; SQLite fallback only for local/test when unset)
    DATABASE_URL: str = ""

    # Supabase Storage
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "residue-images"

    # Configurable pricing rules
    COMMISSION_RATE: float = 0.04
    HANDLING_RATE: float = 0.03
    TRANSPORT_RATE_PER_TONNE_KM: float = 0.60
    TRANSPORT_BASE_FEE_PER_TONNE: float = 150.0
    DEFAULT_DISTANCE_KM: float = 25.0

    # Telephony
    TELEPHONY_PROVIDER: str = "none"  # none | twilio | exotel
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    EXOTEL_API_KEY: str = ""
    EXOTEL_API_TOKEN: str = ""
    EXOTEL_SID: str = ""
    EXOTEL_CALLER_ID: str = ""
    KHETKOSH_HELPLINE_NUMBER: str = "+910000000000"

    # SMS
    SMS_PROVIDER: str = "none"  # none | twilio | msg91
    MSG91_AUTH_KEY: str = ""
    MSG91_SENDER_ID: str = "KHETKS"
    MSG91_TEMPLATE_ID: str = ""

    # AI Voice & Vision
    LLM_PROVIDER: str = "none"  # none | gemini | openai
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    STT_PROVIDER: str = "none"
    DEEPGRAM_API_KEY: str = ""

    TTS_PROVIDER: str = "none"
    ELEVENLABS_API_KEY: str = ""
    ELEVENLABS_VOICE_ID: str = ""

    # Payment Gateway
    PAYMENT_GATEWAY: str = "none"  # none | razorpay | stripe
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    @property
    def effective_database_url(self) -> str:
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        default_sqlite = BASE_DIR / "khetkosh_dev.db"
        return f"sqlite:///{default_sqlite.as_posix()}"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def uploads_dir(self) -> Path:
        path = BASE_DIR / "uploads"
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
