"""Phases 313-316 tests: OCPP 2.0.1 StatusNotification, action toast, and demo docs sync."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_status_notification_endpoint() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/evse/evse-1/ocpp201/status-notification")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "Accepted"
        assert body["evse_id"] == "evse-1"
        assert body["protocol"] == "ocpp2.0.1"
        assert body["payload"]["connectorStatus"] in {"Available", "Occupied", "Faulted"}

        logs = client.get("/api/ocpp/logs").json()
        assert any(entry["action"] == "StatusNotification" and entry["evse_id"] == "evse-1" for entry in logs)

        catalog = client.get("/api/system/endpoints").json()
        assert "/api/evse/{evse_id}/ocpp201/status-notification" in catalog["endpoints"]
    finally:
        app.state.core = prev_core


def test_phases_313_316_toast_ui_and_demo_docs_sync() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "DEMO_GUIDE.md").read_text(encoding="utf-8")
    script = (ROOT / "docs" / "DEMO_SCRIPT.md").read_text(encoding="utf-8")

    assert 'id="action-toast"' in html and "triggerOcpp2Status()" in html
    assert "showActionToast(" in audit_js and "triggerOcpp2Status(" in audit_js
    assert ".action-toast" in css
    assert "/ocpp201/status-notification" in demo
    assert "btn_ocpp2_status" in i18n and "2.0.1 Durum Bildirimi" in i18n
    assert "Light/Dark" not in guide and "Pure Light Theme" in guide
    assert "v3.44.0" in script
    assert "?v=3." in html
