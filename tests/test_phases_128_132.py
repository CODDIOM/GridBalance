"""Tests for Phases 128-132: 3-phase auto-balance, Auto-BESS, OCPP live console, and UI/demo parity."""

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
        yield TestClient(app)
    finally:
        app.state.core = prev_core


def test_auto_balance_phases_and_imbalance_snapshot() -> None:
    with _isolated_client() as client:
        client.post("/api/evse/evse-1/action", json={"action": "set_phase", "phases": 1, "assigned_phase": "L1"})
        client.post("/api/evse/evse-2/action", json={"action": "set_phase", "phases": 1, "assigned_phase": "L1"})

        res = client.post("/api/phases/auto-balance")
        assert res.status_code == 200
        reassigned = res.json()["reassigned"]
        assert "evse-1" in reassigned
        assert "evse-2" in reassigned
        assert reassigned["evse-1"] != reassigned["evse-2"]

        snap = client.get("/api/snapshot").json()
        assert "phase_imbalance_a" in snap
        assert snap["phase_imbalance_a"] >= 0.0


def test_auto_bess_toggle_and_snapshot() -> None:
    with _isolated_client() as client:
        res_on = client.post("/api/bess/auto?enabled=true")
        assert res_on.status_code == 200
        assert res_on.json()["auto_bess_enabled"] is True

        snap = client.get("/api/snapshot").json()
        assert snap["auto_bess_enabled"] is True

        res_off = client.post("/api/bess/auto?enabled=false")
        assert res_off.status_code == 200
        assert res_off.json()["auto_bess_enabled"] is False


def test_ocpp_live_logs_endpoint() -> None:
    with _isolated_client() as client:
        client.post(
            "/api/evse/evse-1/remote-start",
            json={"idTag": "RFID-OCPP-TEST", "connectorId": 1},
        )
        logs_res = client.get("/api/ocpp/logs")
        assert logs_res.status_code == 200
        logs = logs_res.json()
        assert len(logs) >= 1
        assert logs[0]["action"] == "RemoteStartTransaction"
        assert logs[0]["evse_id"] == "evse-1"


def test_phases_128_132_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "phase-imbalance-pill" in html
    assert "compare-pill" in html
    assert "btn-auto-bess" in html
    assert "btn-auto-balance" in html
    assert "ocpp-live-list" in html
    assert "toggleAutoBess" in app_js
    assert "autoBalancePhases" in app_js
    assert "/api/ocpp/logs" in audit_js
    assert "/api/bess/auto" in demo_js
    assert "/api/phases/auto-balance" in demo_js
    assert "phase_imbalance_a" in demo_js
    assert "ocpp_console_title" in i18n_js
