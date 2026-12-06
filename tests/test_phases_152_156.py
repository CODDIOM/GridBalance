"""Tests for Phases 152-156: kW power telemetry, OCPP TriggerMessage, print report meta, and parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_kw_power_telemetry_and_trigger_meter() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        snap = client.get("/api/snapshot").json()
        assert snap["managed_power_kw"] > 0.0
        assert snap["unmanaged_power_kw"] >= snap["managed_power_kw"]

        trig = client.post("/api/evse/evse-1/trigger-meter")
        assert trig.status_code == 200
        data = trig.json()
        assert data["status"] == "Accepted"
        assert data["meter"]["requestedMessage"] == "MeterValues"

        logs = client.get("/api/ocpp/logs").json()
        assert any(l["action"] == "TriggerMessage" and l["evse_id"] == "evse-1" for l in logs)
    finally:
        app.state.core = prev_core


def test_phases_152_156_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "print-report-meta" in html
    assert "triggerOcppMeter" in html
    assert "?v=2.6.0" in html or "?v=2.7.0" in html or "?v=2.8.0" in html
    assert "managed_power_kw" in app_js
    assert "triggerOcppMeter" in audit_js
    assert "print-report-meta" in audit_js
    assert "managed_power_kw" in demo_js
    assert "/trigger-meter" in demo_js
    assert "btn_trigger_ocpp" in i18n_js
