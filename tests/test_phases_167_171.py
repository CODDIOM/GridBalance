"""Tests for Phases 167-171: OCPP UnlockConnector, ClearCache, /api/benchmark, and v2.9.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from shared.config import APP_VERSION


def test_unlock_clear_cache_and_benchmark() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        res_unlock = client.post("/api/evse/evse-1/unlock")
        assert res_unlock.status_code == 200
        assert res_unlock.json()["status"] == "Unlocked"
        assert core.evses["evse-1"].connected_vehicle is False

        res_cache = client.post("/api/evse/evse-1/clear-cache")
        assert res_cache.status_code == 200
        assert res_cache.json()["status"] == "Accepted"

        logs = client.get("/api/ocpp/logs").json()
        assert any(entry["action"] == "UnlockConnector" for entry in logs)
        assert any(entry["action"] == "ClearCache" for entry in logs)

        bench = client.get("/api/benchmark").json()
        assert bench["version"] == APP_VERSION
        assert bench["overall_status"] == "PASS"
        assert bench["checks"]["exceedance_zero"] is True
        assert bench["checks"]["latency_under_2s"] is True
    finally:
        app.state.core = prev_core


def test_phases_167_171_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/benchmark" in html
    assert "unlockConnector" in html
    assert "clearOcppCache" in html
    assert "?v=2." in html or "?v=3." in html
    assert "unlockConnector" in audit_js
    assert "clearOcppCache" in audit_js
    assert "/api/benchmark" in demo_js
    assert "/unlock" in demo_js
    assert "btn_unlock_evse" in i18n_js
    assert "btn_clear_cache" in i18n_js
