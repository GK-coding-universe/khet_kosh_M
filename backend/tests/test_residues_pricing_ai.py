import io
from PIL import Image

from tests.conftest import auth_headers, register_and_login


def test_residue_lifecycle_pricing_ai_image_and_verification(client):
    farmer_user, farmer_token = register_and_login(
        client, full_name="Baldev Singh", phone="9300000001", role="farmer", state="Punjab", district="Ludhiana", village="Jagraon"
    )
    _, agent_token = register_and_login(
        client, full_name="Agent Kaur", phone="9300000002", role="agent", state="Punjab", district="Ludhiana"
    )

    types = client.get("/api/residues/types").json()
    assert len(types) >= 7
    paddy = next(t for t in types if t["name"] == "Paddy Straw")

    # 1. Price estimator API
    est = client.post(
        "/api/residues/estimate-price",
        json={
            "residue_type_id": paddy["id"],
            "quantity": 20,
            "unit": "tonnes",
            "quality_grade": "standard",
            "moisture_percent": 14.0,
            "distance_km": 30,
        },
    )
    assert est.status_code == 200
    est_data = est.json()
    assert est_data["gross_value"] == 36000.0
    assert est_data["service_commission"] == 1440.0
    assert est_data["net_farmer_payout"] < est_data["gross_value"]

    # 2. AI image identification (real Pillow image bytes)
    img_buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(215, 185, 95)).save(img_buf, format="PNG")
    img_buf.seek(0)
    ai_res = client.post(
        "/api/residues/identify-image?save_upload=true",
        files={"file": ("paddy_straw_sample.png", img_buf, "image/png")},
    )
    assert ai_res.status_code == 200
    ai_data = ai_res.json()
    assert ai_data["identified_residue_type"] == "Paddy Straw"
    assert ai_data["human_verification_required"] is True
    assert ai_data["uploaded_url"].startswith("/uploads/")

    # 3. Farmer creates listing -> starts pending_verification
    create_res = client.post(
        "/api/residues",
        headers=auth_headers(farmer_token),
        json={
            "residue_type_id": paddy["id"],
            "total_quantity": 25.0,
            "quantity_unit": "tonnes",
            "moisture_percent": 14.0,
            "quality_grade": "standard",
            "storage_condition": "Baled & covered",
            "image_urls": [ai_data["uploaded_url"]],
            "ai_identified_type": ai_data["identified_residue_type"],
            "ai_confidence": ai_data["confidence"],
        },
    )
    assert create_res.status_code == 201, create_res.text
    listing = create_res.json()
    assert listing["verification_status"] == "pending_verification"
    assert listing["available_quantity"] == 25.0

    # Farmer cannot verify own listing
    self_verify = client.post(
        f"/api/residues/{listing['id']}/verify",
        headers=auth_headers(farmer_token),
        json={"verification_status": "verified"},
    )
    assert self_verify.status_code == 403

    # Village Agent verifies listing
    verify_res = client.post(
        f"/api/residues/{listing['id']}/verify",
        headers=auth_headers(agent_token),
        json={"verification_status": "verified", "quality_grade": "premium"},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["verification_status"] == "verified"
    assert verify_res.json()["quality_grade"] == "premium"

    # Edit & Delete check
    upd = client.patch(
        f"/api/residues/{listing['id']}",
        headers=auth_headers(farmer_token),
        json={"storage_condition": "Warehouse"},
    )
    assert upd.status_code == 200
    assert upd.json()["storage_condition"] == "Warehouse"
