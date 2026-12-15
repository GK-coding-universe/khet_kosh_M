def test_frontend_assets_and_public_endpoints(client):
    home = client.get("/")
    assert home.status_code == 200
    assert "KhetKosh" in home.text
    assert 'id="workspace"' in home.text

    css = client.get("/style.css")
    assert css.status_code == 200
    assert "--forest" in css.text

    js = client.get("/script.js")
    assert js.status_code == 200
    assert "/api" in js.text

    hero = client.get("/hero.png")
    assert hero.status_code == 200

    docs = client.get("/docs")
    assert docs.status_code == 200

    impact = client.get("/api/admin/public-impact")
    assert impact.status_code == 200
    assert "tonnes_listed" in impact.json()

    status_ep = client.get("/api/calls/provider-status")
    assert status_ep.status_code == 200
    assert "telephony" in status_ep.json()
