"""Phases 309-312 tests: OCPP 2.0.1 Device Model endpoint, inspector modal, and docs sync."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_device_model_endpoint() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/evse/evse-2/ocpp201")
        assert res.status_code == 200
        body = res.json()
        assert body["protocol"] == "ocpp2.0.1"
        assert body["evse_id"] == "evse-2"
        assert body["variables"]["ChargingRateUnit"] == "A"
        assert "MaxCurrentA" in body["variables"]

        missing = client.get("/api/evse/evse-999/ocpp201")
        assert missing.status_code == 404
        for suffix in (
            "remote-start",
            "remote-stop",
            "reset",
            "fault",
            "trigger-meter",
            "get-config",
            "availability",
            "unlock",
            "clear-cache",
            "ocpp201/security-event",
            "ocpp201/transaction-event",
            "ocpp201/get-variables",
            "ocpp201/set-variables",
            "ocpp201/notify-report",
            "ocpp201/boot-notification",
            "ocpp201/heartbeat",
            "ocpp201/status-notification",
        ):
            res = client.post(f"/api/evse/evse-999/{suffix}", json={})
            assert res.status_code == 404, (suffix, res.status_code)

        catalog = client.get("/api/system/endpoints").json()
        assert "/api/evse/{evse_id}/ocpp201" in catalog["endpoints"]
    finally:
        app.state.core = prev_core


def test_phases_309_312_ui_and_architecture_docs_sync() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    arch = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    report = (ROOT / "docs" / "FINAL_REPORT.md").read_text(encoding="utf-8")

    assert "inspectOcpp2Model()" in html
    assert "inspectOcpp2Model(" in audit_js
    assert 'endsWith("/ocpp201")' in demo
    assert "btn_ocpp2_model" in i18n and "2.0.1 Cihaz Modeli" in i18n
    assert "OCPP 2.0.1" in arch
    assert "v3.32.0" in report
    assert "?v=3." in html
