# KhetKosh Backend (FastAPI + SQLAlchemy + PostgreSQL/Supabase)

## 1. Architecture Overview

- **Backend**: Python, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic migrations
- **Database**: PostgreSQL (Supabase) via `DATABASE_URL` (local SQLite fallback when `DATABASE_URL` is blank)
- **Storage**: Supabase Storage (`residue-images` bucket) with automatic local disk fallback (`/uploads`) when Supabase credentials are unset
- **Security**: `bcrypt` password hashing, JWT Bearer authentication (`PyJWT`), strict role-based access control (`farmer`, `industry`, `agent`, `admin`), phone OTP verification, and password reset
- **AI Calling Agent**: Modular multilingual voice pipeline (`hi`, `en`, `mr`) with Twilio/Exotel webhooks, structured entity extraction -> draft residue listing creation (`pending_verification`), recording consent enforcement, and human agent escalation

---

## 2. Quick Start (Local Development)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Run Alembic migrations:

```powershell
alembic upgrade head
```

Start the FastAPI server (serves both `/api/*` and the existing root frontend at `/`):

```powershell
uvicorn app.main:app --reload --port 8000
```

- Web App: http://127.0.0.1:8000/
- Swagger API Docs: http://127.0.0.1:8000/docs
- Health Check: http://127.0.0.1:8000/api/health

### Seeded Development Accounts
When starting on a fresh database, `app/utils/seed.py` seeds the 7 residue types, initial marketplace listings, vehicles, and 4 role accounts:
- **Admin**: phone `9000000001` / password `Admin@123`
- **Village Agent**: phone `9000000002` / password `Agent@123`
- **Industry Buyer**: phone `9000000003` / password `Buyer@123`
- **Farmer**: phone `9810000001` / password `Farmer@123`

---

## 3. Connecting Supabase PostgreSQL & Storage

1. Create a Supabase project and copy your PostgreSQL connection string (Transaction/Session Pooler or Direct URI):
   ```env
   DATABASE_URL=postgresql+psycopg2://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
2. Run migrations against Supabase:
   ```powershell
   alembic upgrade head
   ```
3. To store uploaded residue photos in Supabase Storage, create a public bucket named `residue-images` and set:
   ```env
   SUPABASE_URL=https://<PROJECT_REF>.supabase.co
   SUPABASE_ANON_KEY=...
   SUPABASE_SERVICE_ROLE_KEY=...
   SUPABASE_STORAGE_BUCKET=residue-images
   ```

---

## 4. External Provider Credentials Checklist

All external integrations are **honest and configurable** — KhetKosh never fabricates successful calls, SMS deliveries, or payment confirmations when credentials are missing.

| Capability | Env Vars Required | Behavior When Unset |
|---|---|---|
| **Telephony (Outbound/Inbound Calls)** | `TELEPHONY_PROVIDER=twilio` + `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` (or `EXOTEL_*`) + `PUBLIC_BASE_URL` | Outbound call records `call_status="provider_not_configured"` and exposes interactive pipeline testing via `/api/calls/{id}/turn`. |
| **SMS Alerts & OTP** | `SMS_PROVIDER=twilio` (or `msg91` + `MSG91_AUTH_KEY`) | Records `status="provider_not_configured"`; in `DEBUG=true`, returns `dev_otp_preview`. |
| **AI Vision & Multilingual LLM** | `LLM_PROVIDER=gemini` + `GEMINI_API_KEY` (or `openai` + `OPENAI_API_KEY`) | Falls back to built-in OpenCV/Pillow image heuristics (`human_verification_required=true`) and built-in Hindi/English/Marathi entity extractor. |
| **Speech-to-Text / Text-to-Speech** | `STT_PROVIDER=deepgram` + `DEEPGRAM_API_KEY`, `TTS_PROVIDER=elevenlabs` + `ELEVENLABS_API_KEY` | Uses telephony provider speech recognition (`<Gather input="speech">`) and `<Say>` voices. |
| **Payment Gateway** | `PAYMENT_GATEWAY=razorpay` + `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` (or `stripe`) | Enforces explicit `payment_reference` (UTR) + `verified_confirmation=true` before allowing `successful` status. |

---

## 5. Running Tests

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
