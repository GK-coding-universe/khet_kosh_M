import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("TELEPHONY_PROVIDER", "none")
os.environ.setdefault("SMS_PROVIDER", "none")
os.environ.setdefault("PAYMENT_GATEWAY", "none")

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.utils.seed import seed_residue_types  # noqa: E402


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test_khetkosh.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragma(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    seed_residue_types(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register_and_login(
    client: TestClient,
    *,
    full_name: str,
    phone: str,
    role: str,
    password: str = "Pass@1234",
    email: str | None = None,
    **extra,
) -> tuple[dict, str]:
    payload = {
        "full_name": full_name,
        "phone": phone,
        "password": password,
        "role": role,
        **extra,
    }
    if email:
        payload["email"] = email
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 201, res.text
    data = res.json()
    return data["user"], data["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
