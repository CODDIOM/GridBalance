"""Tests for Phases 182-186: /api/fleet/profiles, per-EVSE billing strip, Datasets JSON, and v3.3.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app


def test_fleet_profiles_endpoint() -> None:
    client = TestClient(app)
    res = client.get("/api/fleet/profiles")
    assert res.status_code == 200
    data = res.json()
    fleet = data["ev_fleet"]
    assert fleet["evse-1"]["vehicle"] == "Togg T10X LR"
    assert fleet["evse-1"]["battery_kwh"] == 88.5
    assert fleet["evse-4"]["battery_kwh"] == 60.4


def test_phases_182_186_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "per-evse-billing-strip" in html
    assert "/api/datasets" in html
    assert "?v=3.3.0" in html
    assert "per-evse-billing-strip" in audit_js
    assert "per_evse" in demo_js
    assert "/api/fleet/profiles" in demo_js
    assert "btn_datasets_json" in i18n_js
