"""Tests for Phases 187-191: solar_kw, solar_share_pct in /api/summary, Reset Filters, and v3.4.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_summary_solar_kw_and_share_pct() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        core.base_load_a = 40.0
        core.solar_generation_a = 20.0
        client = TestClient(app)
        summary = client.get("/api/summary").json()
        assert summary["version"].startswith("3.")
        assert summary["solar_kw"] > 0.0
        assert summary["net_base_kw"] >= 0.0
        assert 0.0 < summary["solar_share_pct"] <= 100.0
    finally:
        app.state.core = prev_core


def test_phases_187_191_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "bill-solar-share" in html
    assert "resetSessionFilters" in html
    assert "?v=3." in html
    assert "resetSessionFilters" in audit_js
    assert "updateSolarShareBadge" in audit_js
    assert "solar_share_pct" in demo_js
    assert "solar_kw" in demo_js
    assert "btn_reset_filters" in i18n_js
    assert "bill_solar_lbl" in i18n_js
