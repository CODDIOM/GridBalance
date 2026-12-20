"""Phases 229-232 tests: /api/analytics/efficiency, chargingGlow animation, and v3.13.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from shared.config import APP_VERSION

ROOT = Path(__file__).resolve().parent.parent


def test_efficiency_analytics_endpoint_and_v313() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/analytics/efficiency")
        assert res.status_code == 200
        body = res.json()
        assert body["version"] == APP_VERSION
        assert "peak_shaving_kw" in body
        assert body["epdk_peak_savings_pct"] == 62.2
    finally:
        app.state.core = prev_core


def test_phases_229_232_ui_css_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/analytics/efficiency" in html
    assert "btn_efficiency_json" in html and "btn_efficiency_json" in i18n
    assert "?v=3." in html
    assert "@keyframes chargingGlow" in css
    assert "/api/analytics/efficiency" in demo
