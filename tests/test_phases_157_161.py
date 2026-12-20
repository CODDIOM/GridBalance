"""Tests for Phases 157-161: OCPP GetConfiguration, CO2 tree eq, bulk EVSE fleet control, and parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_ocpp_get_config_trees_eq_and_bulk_evse() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        # Phase 157: OCPP GetConfiguration
        cfg_res = client.post("/api/evse/evse-1/get-config")
        assert cfg_res.status_code == 200
        cfg = cfg_res.json()
        assert cfg["status"] == "Accepted"
        assert cfg["configuration"]["MeterValueSampleInterval"] == 2

        logs = client.get("/api/ocpp/logs").json()
        assert any(entry["action"] == "GetConfiguration" and entry["evse_id"] == "evse-1" for entry in logs)

        # Phase 158: CO2 tree equivalent in analytics
        core.total_energy_kwh = 50.0
        analytics = client.get("/api/analytics").json()
        assert analytics["co2_avoided_kg"] == 21.0
        assert analytics["co2_avoided_trees_eq"] == 1.0

        # Phase 159: Bulk EVSE plug / unplug all
        unplug_res = client.post("/api/evses/bulk?action=unplug")
        assert unplug_res.status_code == 200
        assert all(not e.connected_vehicle for e in core.evses.values())

        plug_res = client.post("/api/evses/bulk?action=plug")
        assert plug_res.status_code == 200
        assert all(e.connected_vehicle for e in core.evses.values())
    finally:
        app.state.core = prev_core


def test_phases_157_161_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "triggerOcppGetConfig" in html
    assert "bulkEvseAction" in html
    assert "?v=2." in html or "?v=3." in html
    assert "triggerOcppGetConfig" in audit_js
    assert "bulkEvseAction" in audit_js
    assert "(kg / 21).toFixed(2)" in audit_js
    assert "ağaç" in audit_js and "trees" in audit_js
    assert "/get-config" in demo_js
    assert "/api/evses/bulk" in demo_js
    assert "btn_get_config" in i18n_js
    assert "btn_plug_all" in i18n_js
    assert "btn_unplug_all" in i18n_js
