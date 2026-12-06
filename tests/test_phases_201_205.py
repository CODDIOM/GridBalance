"""Phases 201-205 tests: EPDK peak-vs-off-peak savings, Fleet JSON toolbar link, and v3.7.0 parity."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


ROOT = Path(__file__).resolve().parent.parent


def test_epdk_peak_vs_off_peak_savings_and_fleet_profiles() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/tariffs/epdk")
        assert res.status_code == 200
        body = res.json()
        assert body["peak_vs_off_peak_savings_pct"] == 62.2

        fleet = client.get("/api/fleet/profiles")
        assert fleet.status_code == 200
        assert "ev_fleet" in fleet.json()
    finally:
        app.state.core = prev_core


def test_phases_201_205_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/fleet/profiles" in html
    assert "btn_fleet_json" in html and "btn_fleet_json" in i18n
    assert "?v=3.7.0" in html
    assert "peak_vs_off_peak_savings_pct" in demo
