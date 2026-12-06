"""Phases 206-210 tests: 24h solar PV yield, grid CO2 factor in summary, and v3.8.0 parity."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


ROOT = Path(__file__).resolve().parent.parent


def test_solar_forecast_24h_yield_and_summary_v38() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        solar = client.get("/api/solar/forecast")
        assert solar.status_code == 200
        s_body = solar.json()
        assert s_body["peak_solar_kw"] > 0
        assert s_body["total_solar_kwh_24h"] > 100

        summary = client.get("/api/summary")
        assert summary.status_code == 200
        sum_body = summary.json()
        assert sum_body["version"].startswith("3.")
        assert sum_body["grid_co2_kg_per_kwh"] == 0.42
    finally:
        app.state.core = prev_core


def test_phases_206_210_ui_docs_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "?v=3." in html
    assert "total_solar_kwh_24h" in demo
    assert "grid_co2_kg_per_kwh" in demo
    assert "v3.8.0" in readme
