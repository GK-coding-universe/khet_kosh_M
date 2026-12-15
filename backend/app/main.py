from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import PROJECT_ROOT, get_settings
from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.routes import (
    admin,
    agents,
    auth,
    calls,
    farmer_pass,
    farmers,
    industries,
    marketplace,
    notifications,
    orders,
    payments,
    pickups,
    residues,
)
from app.utils.seed import seed_initial_database

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure schema exists when running locally and seed initial catalog data idempotently.
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "KhetKosh – AI-Powered Agricultural Residue Management and Marketplace REST API. "
        "Connects farmers, village agents, and industrial buyers with transparent pricing, "
        "collective matching, logistics scheduling, Farmer Pass, and multilingual AI voice calling."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register all API routers under /api
API_PREFIX = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(farmers.router, prefix=API_PREFIX)
app.include_router(agents.router, prefix=API_PREFIX)
app.include_router(industries.router, prefix=API_PREFIX)
app.include_router(residues.router, prefix=API_PREFIX)
app.include_router(marketplace.router, prefix=API_PREFIX)
app.include_router(orders.router, prefix=API_PREFIX)
app.include_router(pickups.router, prefix=API_PREFIX)
app.include_router(payments.router, prefix=API_PREFIX)
app.include_router(calls.router, prefix=API_PREFIX)
app.include_router(farmer_pass.router, prefix=API_PREFIX)
app.include_router(notifications.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)


@app.get("/api/health", tags=["Health"])
def health_check():
    db_ok = False
    db_backend = "postgresql" if "postgres" in settings.effective_database_url else "sqlite"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database_connected": db_ok,
        "database_backend": db_backend,
        "app_env": settings.APP_ENV,
    }


# Serve local uploaded residue images
app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")


# Serve existing root frontend files cleanly without moving or duplicating them
@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(PROJECT_ROOT / "index.html")


@app.get("/style.css", include_in_schema=False)
def serve_css():
    return FileResponse(PROJECT_ROOT / "style.css", media_type="text/css")


@app.get("/script.js", include_in_schema=False)
def serve_js():
    return FileResponse(PROJECT_ROOT / "script.js", media_type="application/javascript")


@app.get("/hero.png", include_in_schema=False)
def serve_hero():
    return FileResponse(PROJECT_ROOT / "hero.png", media_type="image/png")
