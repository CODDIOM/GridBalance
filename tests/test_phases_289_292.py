"""Phases 289-292 tests: OCPP 2.0.1 SetVariables endpoint, IEC bounds, UI/demo parity, and v3.27.0 sync."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_set_variables_endpoint_and_bounds() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/evse/evse-1/ocpp201/set-variables?variable=MaxCurrentA&value=20.0")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "Accepted"
        assert body["evse_id"] == "evse-1"
        assert body["protocol"] == "ocpp2.0.1"
        item = body["payload"]["setVariableResult"][0]
        assert item["attributeStatus"] == "Accepted"
        assert item["variable"] == "MaxCurrentA"
        assert item["attributeValue"] == "20.0"

        bad_high = client.post("/api/evse/evse-1/ocpp201/set-variables?variable=MaxCurrentA&value=40.0")
        assert bad_high.status_code == 400
        bad_low = client.post("/api/evse/evse-1/ocpp201/set-variables?variable=MaxCurrentA&value=3.0")
        assert bad_low.status_code == 400

        logs = client.get("/api/ocpp/logs").json()
        actions = {entry["action"] for entry in logs}
        assert "SetVariables" in actions
    finally:
        app.state.core = prev_core


def test_phases_289_292_ui_docs_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    slides = (ROOT / "docs" / "SLIDES.md").read_text(encoding="utf-8")

    assert "triggerOcpp2SetVars()" in html
    assert "triggerOcpp2SetVars" in audit_js
    assert "/ocpp201/set-variables" in demo
    assert "btn_ocpp2_setvars" in i18n
    assert "2.0.1 Değişken Ata" in i18n
    assert "?v=3." in html
    assert "v3." in html
    assert "v3." in readme and "SetVariables" in readme and "135+" in readme
    assert "v3." in slides and "Verified Final Results" in slides
