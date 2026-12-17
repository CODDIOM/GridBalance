"""Tests for Phases 133-137: thermal drift, EVSE ETA, monthly billing projection, shortcuts, and a11y."""

from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


@contextmanager
def _isolated_client():
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        yield TestClient(app), core
    finally:
        app.state.core = prev_core


def test_auto_thermal_drift_physics() -> None:
    with _isolated_client() as (client, core):
        res = client.post("/api/derating/auto?enabled=true")
        assert res.status_code == 200
        assert res.json()["auto_thermal_enabled"] is True

        core.base_load_a = 85.0
        start_temp = core.transformer_temp_c
        core.run_control_cycle()
        assert core.transformer_temp_c > start_temp

        core.base_load_a = 20.0
        warm_temp = core.transformer_temp_c
        core.run_control_cycle()
        assert core.transformer_temp_c < warm_temp


def test_billing_monthly_projection() -> None:
    with _isolated_client() as (client, core):
        core.estimated_cost_saved_tl = 12.5
        res = client.get("/api/billing")
        assert res.status_code == 200
        data = res.json()
        assert data["projected_monthly_savings_tl"] == 375.0


def test_phases_133_137_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8") + (root / "frontend" / "evse-cards.js").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert 'aria-live="polite"' in html
    assert "bill-monthly-proj" in html
    assert "ETA ~" in app_js
    assert 'addEventListener("keydown"' in app_js
    assert "bill-monthly-proj" in audit_js
    assert "projected_monthly_savings_tl" in demo_js
    assert "bill_monthly_lbl" in i18n_js
