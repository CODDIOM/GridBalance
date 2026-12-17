"""Phases 305-308 tests: OCPP 2.0.1 Heartbeat endpoint, EVSE quick-switch, and v3.31.0."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_heartbeat_and_last_seen_update() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/evse/evse-3/ocpp201/heartbeat")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "Accepted"
        assert body["evse_id"] == "evse-3"
        assert body["protocol"] == "ocpp2.0.1"
        assert body["payload"]["interval"] == 6
        assert "evse-3" in app.state.core.last_seen

        logs = client.get("/api/ocpp/logs").json()
        assert any(entry["action"] == "Heartbeat" and entry["evse_id"] == "evse-3" for entry in logs)

        catalog = client.get("/api/system/endpoints").json()
        assert "/api/evse/{evse_id}/ocpp201/heartbeat" in catalog["endpoints"]
    finally:
        app.state.core = prev_core


def test_phases_305_308_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8") + (ROOT / "frontend" / "evse-cards.js").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "triggerOcpp2Heartbeat()" in html
    assert "openOcppConsole(" in app_js and "openOcppConsole(" in audit_js
    assert "/ocpp201/heartbeat" in demo
    assert "btn_ocpp2_hb" in i18n and "2.0.1 Yaşam Sinyali" in i18n
    assert "Heartbeat" in readme
    assert "?v=3." in html
