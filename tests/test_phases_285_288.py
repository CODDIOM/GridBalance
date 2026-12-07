"""Phases 285-288 tests: OCPP 2.0.1 GetVariables endpoint, UI control, demo parity, and v3.26.0."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_get_variables_endpoint() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/evse/evse-1/ocpp201/get-variables")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "Accepted"
        assert body["evse_id"] == "evse-1"
        assert body["protocol"] == "ocpp2.0.1"
        results = body["payload"]["getVariableResult"]
        variables = {item["variable"]: item for item in results}
        assert variables["MaxCurrentA"]["attributeStatus"] == "Accepted"
        assert variables["ChargingRateUnit"]["attributeValue"] == "A"

        logs = client.get("/api/ocpp/logs").json()
        actions = {entry["action"] for entry in logs}
        assert "GetVariables" in actions
    finally:
        app.state.core = prev_core


def test_phases_285_288_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "triggerOcpp2Vars()" in html
    assert "triggerOcpp2Vars" in audit_js
    assert "/ocpp201/get-variables" in demo
    assert "btn_ocpp2_vars" in i18n
    assert "2.0.1 Değişkenleri Al" in i18n
    assert "?v=3.26.0" in html
