"""Phases 277-280 tests: OCPP 2.0.1 diagnostic endpoints/UI, docs sync, and v3.24.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_ocpp201_diagnostic_endpoints() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        sec = client.post("/api/evse/evse-1/ocpp201/security-event")
        assert sec.status_code == 200
        assert sec.json()["protocol"] == "ocpp2.0.1"

        tx = client.post("/api/evse/evse-1/ocpp201/transaction-event")
        assert tx.status_code == 200
        assert tx.json()["protocol"] == "ocpp2.0.1"

        logs = client.get("/api/ocpp/logs").json()
        actions = {entry["action"] for entry in logs}
        assert "SecurityEventNotification" in actions
        assert "TransactionEvent:Updated" in actions
    finally:
        app.state.core = prev_core


def test_phases_277_280_ui_docs_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    slides = (ROOT / "docs" / "SLIDES.md").read_text(encoding="utf-8")

    assert "triggerOcpp2Security()" in html and "triggerOcpp2Tx()" in html
    assert "triggerOcpp2Security" in audit_js and "triggerOcpp2Tx" in audit_js
    assert "/ocpp201/security-event" in demo and "/ocpp201/transaction-event" in demo
    assert "btn_ocpp2_sec" in i18n and "btn_ocpp2_tx" in i18n
    assert "?v=3." in html
    assert "v3." in readme and any(x in readme for x in ("125+", "130+", "135+"))
    assert "v3." in slides and any(x in slides for x in ("125+", "130+", "135+"))
