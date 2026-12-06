"""Tests for Phases 197-200: EPDK 3-Time ToU /api/tariffs/epdk, v3.6.0 milestone, and parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_epdk_tariffs_endpoint() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        core.dataset_hour = "18:00"
        client = TestClient(app)
        res = client.get("/api/tariffs/epdk")
        assert res.status_code == 200
        data = res.json()
        assert data["reference"] == "EPDK 3-Time ToU (TR)"
        assert data["co2_factor_kg_per_kwh"] == 0.42
        assert data["active_tier"] == "peak"
        assert data["windows"]["off_peak"]["rate_tl_per_kwh"] == 1.85
        assert data["windows"]["standard"]["rate_tl_per_kwh"] == 3.20
        assert data["windows"]["peak"]["rate_tl_per_kwh"] == 4.90
    finally:
        app.state.core = prev_core


def test_phases_197_200_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")
    slides = (root / "docs" / "SLIDES.md").read_text(encoding="utf-8")

    assert "/api/tariffs/epdk" in html
    assert "?v=3.6.0" in html
    assert "/api/tariffs/epdk" in demo_js
    assert "btn_epdk_json" in i18n_js
    assert "v3.6.0" in slides
