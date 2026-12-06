"""Phases 237-240 tests: 24h dataset hour scrubber, print report polish, and v3.15.0 parity."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


ROOT = Path(__file__).resolve().parent.parent


def test_dataset_hour_scrubber_endpoint() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        res = client.post("/api/dataset/hour?hour=18")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "scrubbed"
        assert body["hour"] == "18:00"

        epdk = client.get("/api/tariffs/epdk").json()
        assert epdk["active_tier"] == "peak"
    finally:
        app.state.core = prev_core


def test_phases_237_240_ui_print_and_demo_parity() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert 'id="dataset-hour-slider"' in html
    assert "?v=3.15.0" in html
    assert "scrubber_lbl" in html and "scrubber_lbl" in i18n
    assert ".time-scrubber-bar" in css
    assert "scrubDatasetHour" in audit_js
    assert "v3.15.0" in audit_js
    assert "/api/dataset/hour" in demo
