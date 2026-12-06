"""Tests for Phases 142-151: frequency/PF, detailed health, OCPP clear, sessions CSV, Target SoC, and parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_frequency_pf_health_ocpp_clear_and_sessions_export() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        # Phase 142: Target SoC quick-toggle
        res_sched = client.post(
            "/api/evse/evse-1/action",
            json={"action": "set_schedule", "target_soc_pct": 100.0},
        )
        assert res_sched.status_code == 200
        assert core.evses["evse-1"].target_soc_pct == 100.0

        # Phase 143: Frequency & Power Factor in SystemSnapshot
        snap = client.get("/api/snapshot").json()
        assert snap["frequency_hz"] == 50.0
        assert snap["power_factor"] == 0.98

        # Phase 144: Enriched /api/health
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["version"] == "2.5.0"
        assert health["total_cycles"] >= 1
        assert "active_evses" in health

        # Phase 145: Clear OCPP logs
        client.post("/api/evse/evse-1/remote-start", json={"idTag": "RFID-1", "connectorId": 1})
        assert len(client.get("/api/ocpp/logs").json()) >= 1
        del_res = client.delete("/api/ocpp/logs")
        assert del_res.status_code == 200
        assert client.get("/api/ocpp/logs").json() == []

        # Phase 146: Export Sessions CSV
        csv_res = client.get("/api/sessions/export")
        assert csv_res.status_code == 200
        assert "session_id,evse_id,energy_kwh,cost_tl,peak_current_a,throttle_events,status" in csv_res.text
    finally:
        app.state.core = prev_core


def test_phases_142_151_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "/api/sessions/export" in html
    assert "clearOcppLogs" in html
    assert "?v=2.5.0" in html or "?v=2.6.0" in html or "?v=2.7.0" in html or "?v=2.8.0" in html
    assert "toggleTargetSoC" in app_js
    assert "power_factor" in app_js
    assert "clearOcppLogs" in audit_js
    assert "frequency_hz" in demo_js
    assert "/api/sessions/export" in demo_js
    assert "btn_sessions_csv" in i18n_js
    assert "btn_clear_ocpp" in i18n_js
