"""Tests for expanded 13-model EV catalog and custom EV kWh profile support."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_fleet_profiles_returns_13_model_catalog() -> None:
    client = TestClient(app)
    res = client.get("/api/fleet/profiles")
    assert res.status_code == 200
    body = res.json()
    assert "catalog" in body
    catalog = body["catalog"]
    assert len(catalog) >= 13
    for expected in ("Togg T10X", "Hyundai Ioniq 5", "Volvo EX30", "VW ID.4 Pro", "BMW iX1", "MG4 Electric"):
        assert expected in catalog
        assert catalog[expected]["battery_kwh"] > 0


def test_frontend_custom_ev_and_catalog_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    controls = (ROOT / "frontend" / "controls.js").read_text(encoding="utf-8")
    app_js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8") + (ROOT / "frontend" / "evse-cards.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")

    assert 'id="custom-ev-modal"' in html
    assert "EV_VEHICLE_CATALOG" in controls
    assert "openCustomEvModal" in controls and "submitCustomEv" in controls
    assert "__custom__" in app_js and "_customEvCaps" in app_js
    assert "EV_VEHICLE_CATALOG" in demo
