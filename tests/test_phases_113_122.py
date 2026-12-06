"""Tests for Phases 113-122: voltage sag/swell, fault injection, load factor analytics, and UI parity."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_grid_voltage_endpoint_and_snapshot():
    client = TestClient(app)

    res = client.post("/api/grid/voltage", json={"voltage_v": 370.0})
    assert res.status_code == 200
    assert res.json()["voltage_v"] == 370.0

    snap = client.get("/api/snapshot").json()
    assert snap["voltage_v"] == 370.0

    # Restore nominal 400 V
    client.post("/api/grid/voltage", json={"voltage_v": 400.0})


def test_evse_fault_injection_and_clear():
    client = TestClient(app)

    f_res = client.post("/api/evse/evse-2/fault?active=true")
    assert f_res.status_code == 200
    assert f_res.json()["fault_active"] is True

    snap = client.get("/api/snapshot").json()
    ev2 = next(e for e in snap["evses"] if e["evse_id"] == "evse-2")
    assert ev2["status"] == "offline"
    assert ev2["current_a"] == 0.0

    c_res = client.post("/api/evse/evse-2/fault?active=false")
    assert c_res.status_code == 200
    assert c_res.json()["fault_active"] is False


def test_analytics_load_factor_and_active_chargers():
    client = TestClient(app)
    res = client.get("/api/analytics")
    assert res.status_code == 200
    data = res.json()
    assert "feeder_load_factor_pct" in data
    assert "active_chargers" in data


def test_phases_113_119_ui_and_demo_parity():
    index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert 'id="dataset-status"' in index_html
    assert 'id="voltage-slider"' in index_html
    assert "downloadSampleCSV" in audit_js
    assert "/api/grid/voltage" in demo_js
    assert "/fault" in demo_js
    assert "der_voltage" in i18n_js
    assert "btn_sample_csv" in i18n_js
