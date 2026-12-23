"""Tests for Phases 49-54: V2G discharge, RemoteStart/Stop, /api/sites, OCPP WS."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.load_balancer import LoadBalancer
from backend.main import app, state
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry
from simulators.evse_agent import VirtualEVSEAgent


def test_v2g_discharge_reduces_net_base_load_and_is_excluded_from_charging():
    lb = LoadBalancer()
    v2g_ev = EVSETelemetry(
        evse_id="evse-1",
        status=EVSEStatus.CHARGING,
        current_a=0.0,
        power_kw=0.0,
        soc_pct=70.0,
        v2g_enabled=True,
        v2g_discharge_a=10.0,
        connected_vehicle=True,
    )
    charging_ev = EVSETelemetry(
        evse_id="evse-2",
        status=EVSEStatus.CHARGING,
        current_a=0.0,
        power_kw=0.0,
        soc_pct=30.0,
        connected_vehicle=True,
    )
    res = lb.compute_allocations(base_load_a=50.0, evses=[v2g_ev, charging_ev], mode=AllocationMode.EQUAL)
    assert res.allocations["evse-1"] == 0.0
    assert res.allocations["evse-2"] == 32.0


def test_v2g_simulator_and_control_core_offset():
    agent = VirtualEVSEAgent("evse-1", initial_connected=True, initial_soc_pct=60.0)
    agent.v2g_enabled = True
    agent.v2g_discharge_a = 12.0
    telem = agent._step_physics(2.0)
    assert telem.v2g_enabled is True
    assert telem.v2g_discharge_a == 12.0
    assert telem.soc_pct < 60.0
    agent._client.disconnect()

    client = TestClient(app)
    state.base_load_a = 60.0
    state.evses["evse-1"] = telem
    snap = client.get("/api/snapshot").json()
    assert snap["v2g_total_a"] == 12.0
    assert snap["net_base_load_a"] == 48.0
    # Restore evse-1
    state.evses["evse-1"].v2g_enabled = False
    state.evses["evse-1"].v2g_discharge_a = 0.0


def test_ocpp_remote_start_stop_and_sites_endpoint():
    client = TestClient(app)

    rs = client.post("/api/evse/evse-1/remote-start", json={"idTag": "RFID-99", "connectorId": 1})
    assert rs.status_code == 200
    assert rs.json()["status"] == "Accepted"
    assert rs.json()["ocpp"]["action"] == "RemoteStartTransaction"

    rstop = client.post("/api/evse/evse-1/remote-stop")
    assert rstop.status_code == 200
    assert rstop.json()["ocpp"]["action"] == "RemoteStopTransaction"

    sites = client.get("/api/sites")
    assert sites.status_code == 200
    data = sites.json()
    assert [s["site_id"] for s in data] == ["site1", "site2"]
    assert data[0]["active"] is True
    assert data[1]["feeder_limit_a"] == 160.0

    with client.websocket_connect("/ocpp/evse-1", subprotocols=["ocpp1.6"]) as ws:
        ws.send_text(json.dumps([2, "rs-1", "RemoteStartTransaction", {"idTag": "TAG-1"}]))
        assert json.loads(ws.receive_text())[2]["status"] == "Accepted"
        ws.send_text(json.dumps([2, "rst-1", "RemoteStopTransaction", {"transactionId": 1}]))
        assert json.loads(ws.receive_text())[2]["status"] == "Accepted"
