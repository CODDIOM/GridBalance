"""Phases 249-252 tests: /api/system/overview endpoint, Overview JSON link, and v3.18.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_system_overview_endpoint_v318() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/system/overview")
        assert res.status_code == 200
        body = res.json()
        assert body["version"].startswith("3.")
        assert body["health_status"] == "ok"
        assert "epdk_active_tier" in body
        assert "peak_shaving_kw" in body
    finally:
        app.state.core = prev_core


def test_phases_249_252_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/system/overview" in html
    assert "btn_overview_json" in html and "btn_overview_json" in i18n
    assert "?v=3." in html
    assert '"/api/system/overview"' in demo
