import base64
import io
import json
from datetime import datetime, timezone

import qrcode
from sqlalchemy.orm import Session

from app.models.user import Farmer, FarmerPass


def generate_unique_pass_id(db: Session, farmer_id: int) -> str:
    year = datetime.now(timezone.utc).year
    candidate = f"KK-{year}-{farmer_id:04d}"
    existing = db.query(FarmerPass).filter(FarmerPass.pass_id == candidate).first()
    if not existing:
        return candidate
    count = db.query(FarmerPass).count() + 1
    return f"KK-{year}-{count:04d}-{farmer_id}"


def ensure_farmer_pass(db: Session, farmer: Farmer, status: str = "active") -> FarmerPass:
    if farmer.farmer_pass:
        return farmer.farmer_pass

    pass_id = generate_unique_pass_id(db, farmer.id)
    payload = json.dumps(
        {
            "pass_id": pass_id,
            "farmer_id": farmer.id,
            "name": farmer.full_name,
            "phone": farmer.phone,
            "village": farmer.village,
            "district": farmer.district,
            "state": farmer.state,
        },
        ensure_ascii=False,
    )
    fp = FarmerPass(
        pass_id=pass_id,
        farmer_id=farmer.id,
        qr_payload=payload,
        registration_status=status,
    )
    db.add(fp)
    db.flush()
    return fp


def generate_qr_data_url(qr_payload: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(qr_payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#202820", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
