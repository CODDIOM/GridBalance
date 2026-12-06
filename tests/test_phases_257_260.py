"""Phases 257-260 tests: /api/system/kpis compliance endpoint, KPI JSON link, and v3.20.0 parity."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


ROOT = Path(__file__).resolve().parent.parent


def test_system_kpis_endpoint_v320() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/system/kpis")
        assert res.status_code == 200
        body = res.json()
        assert body["version"].startswith("3.")
        assert body["all_targets_met"] is True
        assert body["measured"]["exceedance_pct"] == 0.0
    finally:
        app.state.core = prev_core


def test_phases_257_260_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/system/kpis" in html
    assert "btn_kpi_json" in html and "btn_kpi_json" in i18n
    assert "?v=3." in html
    assert '"/api/system/kpis"' in demo
