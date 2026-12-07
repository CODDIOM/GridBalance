"""Phases 253-256 tests: /api/system/endpoints catalog, API JSON link, and v3.19.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_system_endpoints_catalog_v319() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.get("/api/system/endpoints")
        assert res.status_code == 200
        body = res.json()
        assert body["version"].startswith("3.")
        assert "/api/system/overview" in body["endpoints"]
        assert "/api/tariffs/epdk" in body["endpoints"]
    finally:
        app.state.core = prev_core


def test_phases_253_256_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/system/endpoints" in html
    assert "btn_api_json" in html and "btn_api_json" in i18n
    assert "?v=3." in html
    assert '"/api/system/endpoints"' in demo
