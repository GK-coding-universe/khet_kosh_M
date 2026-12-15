from tests.conftest import auth_headers, register_and_login


def test_agent_registers_offline_farmer_and_pass_lookup(client):
    _, agent_token = register_and_login(
        client, full_name="Seva Agent", phone="9200000001", role="agent", district="Nashik", state="Maharashtra"
    )
    _, other_farmer_token = register_and_login(
        client, full_name="Other Farmer", phone="9200000002", role="farmer", district="Pune", village="Baramati"
    )

    # Village agent registers a farmer without a smartphone
    reg_res = client.post(
        "/api/farmers/agent-register",
        headers=auth_headers(agent_token),
        json={
            "full_name": "Kisan Tukaram",
            "phone": "9200000003",
            "state": "Maharashtra",
            "district": "Nashik",
            "village": "Niphad",
            "preferred_language": "mr",
            "approximate_land_area_acres": 4.5,
            "fpo_or_cooperative": "Godavari FPO",
            "has_smartphone": False,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    farmer = reg_res.json()
    assert farmer["has_smartphone"] is False
    assert farmer["verification_status"] == "verified"
    assert farmer["farmer_pass_id"].startswith("KK-")

    # Farmer cannot register another farmer via agent endpoint
    forbid = client.post(
        "/api/farmers/agent-register",
        headers=auth_headers(other_farmer_token),
        json={
            "full_name": "Blocked",
            "phone": "9200000004",
            "state": "Maharashtra",
            "district": "Pune",
            "village": "Junnar",
        },
    )
    assert forbid.status_code == 403

    # Search Farmer Pass by Pass ID
    search = client.get(
        f"/api/farmer-pass/search?pass_id={farmer['farmer_pass_id']}",
        headers=auth_headers(agent_token),
    )
    assert search.status_code == 200
    assert len(search.json()) == 1
    assert search.json()[0]["farmer_name"] == "Kisan Tukaram"

    # Full Farmer Pass detail includes QR code image
    detail = client.get(
        f"/api/farmer-pass/{farmer['farmer_pass_id']}",
        headers=auth_headers(agent_token),
    )
    assert detail.status_code == 200
    assert detail.json()["qr_image_data_url"].startswith("data:image/png;base64,")
