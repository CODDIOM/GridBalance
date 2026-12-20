"""Phases 265-268 tests: /api/system/timeline 24h curve, Timeline JSON link, and v3.22.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from shared.config import APP_VERSION

ROOT = Path(__file__).resolve().parent.parent


def test_system_timeline_endpoint_v322() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/system/timeline")
        assert res.status_code == 200
        body = res.json()
        assert body["version"] == APP_VERSION
        assert body["count"] >= 12
        first = body["timeline"][0]
        assert "epdk_tier" in first and "recommended_ev_cap_a" in first
    finally:
        app.state.core = prev_core


def test_phases_265_268_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/system/timeline" in html
    assert "btn_timeline_json" in html and "btn_timeline_json" in i18n
    assert "?v=3." in html
    assert '"/api/system/timeline"' in demo
