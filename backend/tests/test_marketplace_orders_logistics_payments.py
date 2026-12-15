from tests.conftest import auth_headers, register_and_login


def test_collective_matching_orders_pickups_and_verified_payments(client):
    _, admin_token = register_and_login(
        client, full_name="Admin", phone="9400000001", role="admin"
    )
    _, agent_token = register_and_login(
        client, full_name="Agent", phone="9400000002", role="agent", district="Nashik", state="Maharashtra"
    )
    f1, f1_token = register_and_login(
        client, full_name="Farmer One", phone="9400000003", role="farmer", district="Nashik", village="Ozar", state="Maharashtra"
    )
    f2, f2_token = register_and_login(
        client, full_name="Farmer Two", phone="9400000004", role="farmer", district="Nashik", village="Niphad", state="Maharashtra"
    )
    _, buyer_token = register_and_login(
        client,
        full_name="GreenPellets Buyer",
        phone="9400000005",
        role="industry",
        industry_name="GreenPellets India",
        industry_location="Pune, Maharashtra",
        district="Pune",
        state="Maharashtra",
    )

    types = client.get("/api/residues/types").json()
    paddy = next(t for t in types if t["name"] == "Paddy Straw")

    # Agent creates two verified listings in Nashik (12t + 10t = 22t)
    l1 = client.post(
        "/api/residues",
        headers=auth_headers(agent_token),
        json={"farmer_id": f1["farmer_id"], "residue_type_id": paddy["id"], "total_quantity": 12.0, "moisture_percent": 13.0},
    ).json()
    l2 = client.post(
        "/api/residues",
        headers=auth_headers(agent_token),
        json={"farmer_id": f2["farmer_id"], "residue_type_id": paddy["id"], "total_quantity": 10.0, "moisture_percent": 14.0},
    ).json()

    # Buyer posts requirement for 20 tonnes -> collective matching proposes combining l1 + l2
    req = client.post(
        "/api/industries/requirements",
        headers=auth_headers(buyer_token),
        json={"residue_type_id": paddy["id"], "required_quantity_tonnes": 20.0, "max_moisture_percent": 18.0},
    )
    assert req.status_code == 201
    req_id = req.json()["id"]

    matches = client.get(
        f"/api/marketplace/requirements/{req_id}/matches",
        headers=auth_headers(buyer_token),
    ).json()
    assert matches["requires_verification_and_approval"] is True
    assert len(matches["collective_matches"]) >= 1
    cluster = matches["collective_matches"][0]
    assert cluster["farmer_count"] == 2
    assert cluster["total_allocated_tonnes"] == 20.0

    # Prevent overselling unavailable quantity
    oversell = client.post(
        "/api/orders",
        headers=auth_headers(buyer_token),
        json={"items": [{"listing_id": l1["id"], "quantity_tonnes": 99.0}]},
    )
    assert oversell.status_code == 400

    # Place collective order (12t from l1 + 8t from l2) -> starts 'requested' (not auto-accepted)
    order_res = client.post(
        "/api/orders",
        headers=auth_headers(buyer_token),
        json={
            "requirement_id": req_id,
            "items": [
                {"listing_id": l1["id"], "quantity_tonnes": 12.0},
                {"listing_id": l2["id"], "quantity_tonnes": 8.0},
            ],
            "delivery_location": "Chakan MIDC, Pune",
        },
    )
    assert order_res.status_code == 201, order_res.text
    order = order_res.json()
    assert order["is_collective"] is True
    assert order["status"] == "requested"
    assert order["total_quantity_tonnes"] == 20.0

    # Listing l1 now has 0 available (sold_out), l2 has 2.0 available
    assert client.get(f"/api/residues/{l1['id']}").json()["availability_status"] == "sold_out"
    assert client.get(f"/api/residues/{l2['id']}").json()["available_quantity"] == 2.0

    # Agent approves order -> 'accepted'
    acc = client.patch(
        f"/api/orders/{order['id']}/status",
        headers=auth_headers(agent_token),
        json={"status": "accepted", "note": "Verified by Nashik village agent"},
    )
    assert acc.status_code == 200
    assert acc.json()["status"] == "accepted"

    # Register vehicle and schedule collective pickup
    veh = client.post(
        "/api/pickups/vehicles",
        headers=auth_headers(agent_token),
        json={
            "registration_number": "MH15AB1234",
            "vehicle_type": "10-Wheeler Truck",
            "capacity_tonnes": 22.0,
            "driver_name": "Raju Driver",
            "driver_phone": "9800001122",
        },
    ).json()

    pkp = client.post(
        "/api/pickups",
        headers=auth_headers(agent_token),
        json={
            "order_id": order["id"],
            "vehicle_id": veh["id"],
            "scheduled_date": "2026-12-20",
            "scheduled_slot": "Morning",
        },
    )
    assert pkp.status_code == 201, pkp.text
    pickup = pkp.json()
    assert pickup["is_collective_pickup"] is True
    assert len(pickup["farmer_stops"]) == 2

    # Update pickup status -> 'delivered' syncs Order to 'delivered'
    pkp_upd = client.patch(
        f"/api/pickups/{pickup['id']}/status",
        headers=auth_headers(agent_token),
        json={"collection_status": "delivered", "quantity_collected_tonnes": 20.0},
    )
    assert pkp_upd.status_code == 200
    assert client.get(f"/api/orders/{order['id']}", headers=auth_headers(buyer_token)).json()["status"] == "delivered"

    # Payment verification check: cannot mark successful without reference + verified_confirmation
    payments = client.get("/api/payments", headers=auth_headers(admin_token)).json()
    assert len(payments) == 2

    unverified_pay = client.patch(
        f"/api/payments/{payments[0]['id']}/status",
        headers=auth_headers(admin_token),
        json={"payment_status": "successful"},
    )
    assert unverified_pay.status_code == 400

    for idx, pay in enumerate(payments, start=1):
        ok_pay = client.patch(
            f"/api/payments/{pay['id']}/status",
            headers=auth_headers(admin_token),
            json={
                "payment_status": "successful",
                "payment_method": "upi",
                "payment_reference": f"UTR20261215000{idx}",
                "verified_confirmation": True,
            },
        )
        assert ok_pay.status_code == 200
        assert ok_pay.json()["gateway_verified"] is True

    # Order automatically becomes completed & payment_status successful
    final_order = client.get(f"/api/orders/{order['id']}", headers=auth_headers(admin_token)).json()
    assert final_order["payment_status"] == "successful"
    assert final_order["status"] == "completed"
