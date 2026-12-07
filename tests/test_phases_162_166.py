"""Tests for Phases 162-166: OCPP ChangeAvailability, /api/summary, and v2.8.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_change_availability_and_executive_summary() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        res_inop = client.post("/api/evse/evse-2/availability?type=Inoperative")
        assert res_inop.status_code == 200
        assert res_inop.json()["type"] == "Inoperative"
        assert core.evses["evse-2"].status.value == "offline"

        res_op = client.post("/api/evse/evse-2/availability?type=Operative")
        assert res_op.status_code == 200
        assert res_op.json()["type"] == "Operative"
        assert core.evses["evse-2"].status.value != "offline"

        logs = client.get("/api/ocpp/logs").json()
        assert any(entry["action"] == "ChangeAvailability" and entry["evse_id"] == "evse-2" for entry in logs)

        summary = client.get("/api/summary").json()
        assert summary["version"].startswith(("2.", "3."))
        assert summary["feeder_limit_a"] == 100.0
        assert "managed_power_kw" in summary
        assert "co2_avoided_kg" in summary
    finally:
        app.state.core = prev_core


def test_phases_162_166_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")

    assert "/api/summary" in html
    assert "?v=2." in html or "?v=3." in html
    assert "/availability" in demo_js
    assert "/api/summary" in demo_js
    assert "btn_summary_json" in i18n_js
    assert "v2.8.0" in readme or "v3." in readme
