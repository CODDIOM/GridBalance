"""Tests for Phases 192-196: /api/solar/forecast, fleet avg SoC & readiness, and v3.5.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_solar_forecast_and_fleet_readiness() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        fc = client.get("/api/solar/forecast").json()
        assert fc["peak_solar_hour"] == "12:00"
        assert fc["peak_solar_a"] == 27.4
        assert len(fc["next_intervals"]) == 3

        core.evses["evse-1"].connected_vehicle = True
        core.evses["evse-1"].soc_pct = 50.0
        summary = client.get("/api/summary").json()
        assert summary["version"].startswith("3.")
        assert summary["avg_soc_pct"] == 50.0
        assert "ready_evs" in summary
    finally:
        app.state.core = prev_core


def test_phases_192_196_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/solar/forecast" in html
    assert "bill-fleet-soc" in html
    assert "?v=3." in html
    assert "bill-fleet-soc" in audit_js
    assert "/api/solar/forecast" in demo_js
    assert "avg_soc_pct" in demo_js
    assert "btn_solar_json" in i18n_js
    assert "bill_fleet_soc_lbl" in i18n_js
