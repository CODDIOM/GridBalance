"""Tests for Phases 19-26: 1P/3P sim, config, OCPP 1.6J WS, analytics, audit, speed, alerts, :memory: DB."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app, state
from shared.models import EVSEStatus
from simulators.evse_agent import VirtualEVSEAgent


def test_in_memory_control_core_isolation():
    core = ControlCoreState(db_path=":memory:")
    snap = core.run_control_cycle()
    assert snap.feeder_limit_a == 100.0
    assert snap.managed_total_a <= 99.0
    core.db.close()


def test_evse_agent_phase_and_speed_physics():
    agent = VirtualEVSEAgent("evse-1", initial_connected=True, initial_soc_pct=20.0)
    agent.phases = 1
    agent.assigned_phase = "L2"
    agent.speed_multiplier = 5.0
    telem = agent._step_physics(2.0)
    assert telem.phases == 1
    assert telem.assigned_phase == "L2"
    assert telem.power_kw > 0.0
    agent._client.disconnect()


def test_config_analytics_audit_speed_and_alerts_endpoints():
    client = TestClient(app)

    # Phase 20: Config GET/POST
    cfg = client.get("/api/config")
    assert cfg.status_code == 200
    assert "safety_margin_a" in cfg.json()

    upd = client.post("/api/config", json={"safety_margin_a": 2.0, "tariff_rates": {"peak": 5.25}})
    assert upd.status_code == 200
    assert upd.json()["safety_margin_a"] == 2.0
    assert upd.json()["tariff_rates"]["peak"] == 5.25
    # Restore default
    client.post("/api/config", json={"safety_margin_a": 1.0, "tariff_rates": {"peak": 4.90}})

    # Phase 22: Analytics
    an = client.get("/api/analytics")
    assert an.status_code == 200
    an_data = an.json()
    assert "peak_shaved_a" in an_data
    assert set(an_data["phase_utilization_pct"].keys()) == {"L1", "L2", "L3"}

    # Phase 23: Audit JSON bundle
    audit = client.get("/api/export/audit")
    assert audit.status_code == 200
    audit_data = audit.json()
    assert "site_config" in audit_data
    assert "analytics" in audit_data

    # Phase 24: Sim speed
    spd = client.post("/api/sim/speed", json={"speed_multiplier": 5.0, "paused": False})
    assert spd.status_code == 200
    assert spd.json()["speed_multiplier"] == 5.0
    client.post("/api/sim/speed", json={"speed_multiplier": 1.0, "paused": False})

    # Phase 19: EVSE set_phase action
    act = client.post(
        "/api/evse/evse-1/action",
        json={"action": "set_phase", "phases": 1, "assigned_phase": "L2"},
    )
    assert act.status_code == 200
    assert act.json()["payload"]["phases"] == 1

    # Phase 25: Clear alerts
    clr = client.delete("/api/alerts")
    assert clr.status_code == 200
    assert len(state.alerts) == 0


def test_ocpp_16j_websocket_adapter():
    client = TestClient(app)
    with client.websocket_connect("/ocpp/evse-1", subprotocols=["ocpp1.6"]) as ws:
        # BootNotification
        ws.send_text(json.dumps([2, "boot-1", "BootNotification", {"chargePointModel": "Wallbox-Pro"}]))
        boot_res = json.loads(ws.receive_text())
        assert boot_res[0] == 3
        assert boot_res[1] == "boot-1"
        assert boot_res[2]["status"] == "Accepted"

        # Heartbeat
        ws.send_text(json.dumps([2, "hb-1", "Heartbeat", {}]))
        hb_res = json.loads(ws.receive_text())
        assert hb_res[0] == 3
        assert "currentTime" in hb_res[2]

        # StatusNotification
        ws.send_text(json.dumps([2, "st-1", "StatusNotification", {"status": "Charging"}]))
        assert json.loads(ws.receive_text())[0] == 3
        assert state.evses["evse-1"].status == EVSEStatus.CHARGING

        # MeterValues
        ws.send_text(
            json.dumps(
                [
                    2,
                    "mv-1",
                    "MeterValues",
                    {
                        "meterValue": [
                            {
                                "sampledValue": [
                                    {"measurand": "Current.Import", "value": "16.5"},
                                    {"measurand": "SoC", "value": "54.0"},
                                ]
                            }
                        ]
                    },
                ]
            )
        )
        assert json.loads(ws.receive_text())[0] == 3
        assert state.evses["evse-1"].current_a == 16.5
        assert state.evses["evse-1"].soc_pct == 54.0
