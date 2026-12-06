"""Phases 211-215 tests: enriched /api/health, Health JSON toolbar link, and v3.9.0 parity."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


ROOT = Path(__file__).resolve().parent.parent


def test_enriched_health_endpoint_v39() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    core.dataset_hour = "14:00"
    app.state.core = core
    try:
        client = TestClient(app)
        res = client.get("/api/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["version"].startswith("3.")
        assert body["feeder_limit_a"] == 100.0
        assert body["dataset_hour"] == "14:00"
    finally:
        app.state.core = prev_core


def test_phases_211_215_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/health" in html
    assert "btn_health_json" in html and "btn_health_json" in i18n
    assert "?v=3." in html
    assert '"/api/health"' in demo
