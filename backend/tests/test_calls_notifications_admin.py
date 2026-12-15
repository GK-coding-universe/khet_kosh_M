from tests.conftest import auth_headers, register_and_login


def test_ai_calling_agent_draft_listing_escalation_notifications_and_analytics(client):
    _, admin_token = register_and_login(
        client, full_name="Admin User", phone="9500000001", role="admin"
    )
    _, agent_token = register_and_login(
        client, full_name="Village Agent", phone="9500000002", role="agent", district="Karnal", state="Haryana"
    )
    farmer, farmer_token = register_and_login(
        client, full_name="Ram Lal", phone="9500000003", role="farmer", district="Karnal", village="Taraori", state="Haryana", preferred_language="hi"
    )

    # 1. Consent required for outbound call
    no_consent = client.post(
        "/api/calls/outbound",
        headers=auth_headers(admin_token),
        json={"farmer_id": farmer["farmer_id"], "language": "hi", "consent_obtained": False},
    )
    assert no_consent.status_code == 400

    # 2. Initiate outbound call: honestly reports telephony_configured=False when TELEPHONY_PROVIDER=none
    call_res = client.post(
        "/api/calls/outbound",
        headers=auth_headers(admin_token),
        json={"farmer_id": farmer["farmer_id"], "language": "hi", "consent_obtained": True, "recording_consent": True},
    )
    assert call_res.status_code == 201, call_res.text
    call_data = call_res.json()
    assert call_data["telephony_configured"] is False
    assert call_data["call_status"] == "provider_not_configured"

    # 3. Multi-turn voice interaction in Hindi/Hinglish: first unclear -> follow-up, then 2 tonnes paddy straw -> draft listing
    turn1 = client.post(
        f"/api/calls/{call_data['id']}/turn",
        json={"speech_text": "haanji mere paas dhaan ki parali hai", "language": "hi"},
    )
    assert turn1.status_code == 200
    assert turn1.json()["draft_listing_id"] is None
    assert turn1.json()["extracted_info"]["residue_type"] == "Paddy Straw"

    turn2 = client.post(
        f"/api/calls/{call_data['id']}/turn",
        json={"speech_text": "2 tonne Taraori gaon me", "language": "hi"},
    )
    assert turn2.status_code == 200
    t2_data = turn2.json()
    assert t2_data["draft_listing_id"] is not None
    assert t2_data["extracted_info"]["quantity"] == 2.0

    # Draft listing exists in DB marked pending_verification
    draft = client.get(f"/api/residues/{t2_data['draft_listing_id']}").json()
    assert draft["verification_status"] == "pending_verification"
    assert draft["availability_status"] == "draft"
    assert draft["source_channel"] == "ai_call"

    # Village agent approves the AI-generated draft listing
    review = client.post(
        f"/api/calls/{call_data['id']}/review-listing",
        headers=auth_headers(agent_token),
        json={"decision": "approve", "verification_notes": "Confirmed on farm visit"},
    )
    assert review.status_code == 200
    assert review.json()["verification_status"] == "verified"
    assert review.json()["availability_status"] == "available"

    # 4. Inbound call + human escalation flow
    inb = client.post(
        "/api/calls/inbound/session",
        json={"phone_number": "9500000003", "language": "en"},
    )
    assert inb.status_code == 201
    inb_id = inb.json()["id"]
    esc_turn = client.post(
        f"/api/calls/{inb_id}/turn",
        json={"speech_text": "Please connect me to a human village agent", "language": "en"},
    )
    assert esc_turn.status_code == 200
    assert esc_turn.json()["intent"] == "human_escalation"
    assert esc_turn.json()["call"]["human_escalation_status"] == "requested"

    # 5. Notifications created for farmer
    notifs = client.get("/api/notifications", headers=auth_headers(farmer_token)).json()
    assert len(notifs) >= 1

    # 6. Admin Analytics reflects live database state
    analytics = client.get("/api/admin/analytics", headers=auth_headers(admin_token)).json()
    assert analytics["total_registered_farmers"] >= 1
    assert analytics["total_residue_listings"] >= 1
    assert analytics["total_ai_calls"] >= 2
    assert len(analytics["village_wise_residue_availability"]) >= 1
