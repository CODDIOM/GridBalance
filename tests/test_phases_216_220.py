"""Phases 216-220 tests: /api/export/ocpp endpoint, OCPP JSON toolbar link, and v3.10.0 parity."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


ROOT = Path(__file__).resolve().parent.parent


def test_export_ocpp_endpoint_and_v310() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        core.run_control_cycle()
        res = client.get("/api/export/ocpp")
        assert res.status_code == 200
        assert "gridbalance_ocpp_logs.json" in res.headers.get("content-disposition", "")
        body = res.json()
        assert body["version"].startswith("3.")
        assert "count" in body and isinstance(body["logs"], list)

        assert client.get("/api/health").json()["version"].startswith("3.")
        assert client.get("/api/summary").json()["version"].startswith("3.")
    finally:
        app.state.core = prev_core


def test_phases_216_220_ui_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/export/ocpp" in html
    assert "btn_ocpp_json" in html and "btn_ocpp_json" in i18n
    assert "?v=3." in html
    assert '"/api/export/ocpp"' in demo
