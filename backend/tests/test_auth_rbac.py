from tests.conftest import auth_headers, register_and_login


def test_registration_login_otp_password_reset_and_rbac(client):
    # 1. Initial admin registration works when no admin exists
    admin_user, admin_token = register_and_login(
        client, full_name="Root Admin", phone="9100000001", role="admin", email="root@khetkosh.in"
    )
    assert admin_user["role"] == "admin"

    # 2. Second public admin registration without admin token is blocked (RBAC)
    blocked = client.post(
        "/api/auth/register",
        json={"full_name": "Fake Admin", "phone": "9100000099", "password": "Password1", "role": "admin"},
    )
    assert blocked.status_code == 403

    # 3. Farmer registration + Farmer Pass auto-issued
    farmer_user, farmer_token = register_and_login(
        client,
        full_name="Vijay Shinde",
        phone="9100000002",
        role="farmer",
        state="Maharashtra",
        district="Nashik",
        village="Ozar",
    )
    assert farmer_user["farmer_id"] is not None
    assert farmer_user["farmer_pass_id"].startswith("KK-")

    # 4. Login with phone and update profile
    login_res = client.post("/api/auth/login", json={"identifier": "9100000002", "password": "Pass@1234"})
    assert login_res.status_code == 200
    assert login_res.json()["user"]["phone"] == "9100000002"

    patch_res = client.patch(
        "/api/auth/me",
        headers=auth_headers(farmer_token),
        json={"preferred_language": "mr"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["preferred_language"] == "mr"

    # 5. Phone OTP verification flow (DEBUG=true returns dev_otp_preview when SMS_PROVIDER=none)
    otp_req = client.post("/api/auth/request-phone-otp", headers=auth_headers(farmer_token), json={})
    assert otp_req.status_code == 200
    otp_code = otp_req.json()["dev_otp_preview"]
    otp_ver = client.post(
        "/api/auth/verify-phone-otp",
        headers=auth_headers(farmer_token),
        json={"otp": otp_code},
    )
    assert otp_ver.status_code == 200
    assert otp_ver.json()["phone_verified"] is True

    # 6. Password reset flow
    reset_req = client.post("/api/auth/request-password-reset", json={"identifier": "9100000002"})
    assert reset_req.status_code == 200
    reset_token = reset_req.json()["dev_reset_token"]
    reset_confirm = client.post(
        "/api/auth/reset-password",
        json={"identifier": "9100000002", "reset_token": reset_token, "new_password": "NewPass@999"},
    )
    assert reset_confirm.status_code == 200

    login_new = client.post("/api/auth/login", json={"identifier": "9100000002", "password": "NewPass@999"})
    assert login_new.status_code == 200

    # 7. RBAC: farmer cannot access admin analytics
    forbidden = client.get("/api/admin/analytics", headers=auth_headers(farmer_token))
    assert forbidden.status_code == 403
    allowed = client.get("/api/admin/analytics", headers=auth_headers(admin_token))
    assert allowed.status_code == 200
