"""Phases 261-264 tests: /api/system/report executive bundle, Report JSON link, and v3.21.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_system_report_endpoint_v321() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/system/report")
        assert res.status_code == 200
        assert "gridbalance_executive_report.json" in res.headers.get("content-disposition", "")
        body = res.json()
        assert body["version"].startswith("3.")
        assert "overview" in body and "kpis" in body
        assert "epdk_tariffs" in body and "solar_forecast" in body
    finally:
        app.state.core = prev_core


def test_phases_261_264_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/system/report" in html
    assert "btn_report_json" in html and "btn_report_json" in i18n
    assert "?v=3." in html
    assert '"/api/system/report"' in demo
