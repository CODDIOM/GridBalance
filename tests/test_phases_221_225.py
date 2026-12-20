"""Phases 221-225 tests: /api/export/config endpoint, Config JSON toolbar link, and v3.11.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from shared.config import APP_VERSION

ROOT = Path(__file__).resolve().parent.parent


def test_export_config_endpoint_and_v311() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/export/config")
        assert res.status_code == 200
        assert "gridbalance_config.json" in res.headers.get("content-disposition", "")
        body = res.json()
        assert body["version"] == APP_VERSION
        assert body["feeder_limit_a"] == 100.0
        assert body["epdk_co2_factor_kg_per_kwh"] == 0.42
        assert "tariff_rates" in body
    finally:
        app.state.core = prev_core


def test_phases_221_225_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/export/config" in html
    assert "btn_config_json" in html and "btn_config_json" in i18n
    assert "?v=3." in html
    assert '"/api/export/config"' in demo
