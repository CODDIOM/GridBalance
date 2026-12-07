"""Phases 297-300 tests: OCPP 2.0.1 BootNotification, endpoint catalog sync, and v3.29.0."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_boot_notification_and_catalog_sync() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/evse/evse-1/ocpp201/boot-notification")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "Accepted"
        assert body["evse_id"] == "evse-1"
        assert body["protocol"] == "ocpp2.0.1"
        assert body["payload"]["reason"] == "PowerUp"
        assert body["payload"]["chargingStation"]["firmwareVersion"] == "v3.29.0"

        logs = client.get("/api/ocpp/logs").json()
        assert any(entry["action"] == "BootNotification" for entry in logs)

        catalog = client.get("/api/system/endpoints").json()
        endpoints = set(catalog["endpoints"])
        assert "/api/evse/{evse_id}/ocpp201/boot-notification" in endpoints
        assert "/api/evse/{evse_id}/ocpp201/notify-report" in endpoints
        assert "/api/sites" in endpoints
    finally:
        app.state.core = prev_core


def test_phases_297_300_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    controls_js = (ROOT / "frontend" / "controls.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "triggerOcpp2Boot()" in html
    assert "triggerOcpp2Boot" in audit_js
    assert "OCPP 1.6J / 2.0.1" in controls_js
    assert "/ocpp201/boot-notification" in demo
    assert "btn_ocpp2_boot" in i18n and "2.0.1 Başlatma Bildirimi" in i18n
    assert "BootNotification" in readme
    assert "?v=3." in html
