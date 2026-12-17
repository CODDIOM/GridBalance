"""Tests for Phases 123-127: sag derating, EV presets, power quality, and CO2 analytics."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.load_balancer import LoadBalancer
from backend.main import app


def test_under_voltage_sag_derating_and_grid_quality_status() -> None:
    lb = LoadBalancer()
    assert lb.effective_feeder_limit(45.0, 400.0) == 100.0
    assert lb.effective_feeder_limit(45.0, 360.0) == 90.0

    client = TestClient(app)
    res_sag = client.post("/api/grid/voltage", json={"voltage_v": 360.0})
    assert res_sag.status_code == 200
    data_sag = res_sag.json()
    assert data_sag["voltage_v"] == 360.0
    assert data_sag["effective_feeder_limit_a"] == 90.0
    assert data_sag["grid_quality_status"] == "sag_derating"

    snap = client.get("/api/snapshot").json()
    assert snap["grid_quality_status"] == "sag_derating"

    res_swell = client.post("/api/grid/voltage", json={"voltage_v": 420.0})
    assert res_swell.status_code == 200
    assert res_swell.json()["grid_quality_status"] == "swell_warning"

    # Restore nominal 400 V
    client.post("/api/grid/voltage", json={"voltage_v": 400.0})


def test_remote_start_with_vehicle_model_and_initial_soc() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/evse/evse-2/remote-start",
        json={
            "idTag": "RFID-FLEET-01",
            "connectorId": 1,
            "vehicle_model": "Togg T10X",
            "initial_soc": 24.0,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "Accepted"
    assert data["ocpp"]["vehicleModel"] == "Togg T10X"
    snap = client.get("/api/snapshot").json()
    ev2 = next(e for e in snap["evses"] if e["evse_id"] == "evse-2")
    assert ev2["soc_pct"] == 24.0


def test_analytics_co2_avoided_and_grid_quality() -> None:
    client = TestClient(app)
    client.post("/api/grid/voltage", json={"voltage_v": 400.0})
    analytics = client.get("/api/analytics").json()
    assert "co2_avoided_kg" in analytics
    assert analytics["co2_avoided_kg"] >= 0.0
    assert analytics["grid_quality_status"] == "nominal"


def test_phases_123_127_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8") + (root / "frontend" / "evse-cards.js").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "power-quality-badge" in html
    assert "bill-co2" in html
    assert "plugPresetEV" in app_js
    assert "power-quality-badge" in app_js
    assert "bill-co2" in audit_js
    assert "grid_quality_status" in demo_js
    assert "initial_soc" in demo_js
    assert "bill_co2_lbl" in i18n_js
