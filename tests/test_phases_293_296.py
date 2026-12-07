"""Phases 293-296 tests: OCPP 2.0.1 NotifyReport endpoint, clickable inspector, Sites JSON, and v3.28.0."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_notify_report_endpoint() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/evse/evse-1/ocpp201/notify-report")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "Accepted"
        assert body["evse_id"] == "evse-1"
        assert body["protocol"] == "ocpp2.0.1"
        report_item = body["payload"]["reportData"][0]
        assert report_item["component"]["name"] == "EVSE"
        assert report_item["variableAttribute"][0]["firmwareVersion"] == "v3.28.0"

        logs = client.get("/api/ocpp/logs").json()
        actions = {entry["action"] for entry in logs}
        assert "NotifyReport" in actions
    finally:
        app.state.core = prev_core


def test_phases_293_296_ui_inspector_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "triggerOcpp2Report()" in html
    assert 'href="/api/sites"' in html and "btn_sites_json" in html
    assert "triggerOcpp2Report" in audit_js and "inspectOcppLog" in audit_js
    assert ".ocpp-clickable" in css
    assert "/ocpp201/notify-report" in demo
    assert "btn_ocpp2_report" in i18n and "2.0.1 Cihaz Raporu" in i18n
    assert "Sahalar JSON" in i18n
    assert "NotifyReport" in readme
    assert "?v=3." in html
