"""Tests for Phases 39-44: run_demo fallback, departure urgency, schedule API, edge_hw, monitoring."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.load_balancer import LoadBalancer
from backend.main import app
from edge_hw.esp32_mqtt_node import build_telemetry_payload
from scripts.run_demo import find_mosquitto
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry
from simulators.evse_agent import VirtualEVSEAgent

ROOT = Path(__file__).resolve().parent.parent


def test_run_demo_find_mosquitto_returns_optional_str():
    res = find_mosquitto()
    assert res is None or isinstance(res, str)


def test_departure_time_urgency_prioritizes_sooner_departure():
    lb = LoadBalancer()
    urgent_ev = EVSETelemetry(
        evse_id="evse-1",
        status=EVSEStatus.CHARGING,
        current_a=0.0,
        power_kw=0.0,
        soc_pct=40.0,
        target_soc_pct=90.0,
        departure_minutes=30,
        priority=1,
        connected_vehicle=True,
    )
    relaxed_ev = EVSETelemetry(
        evse_id="evse-2",
        status=EVSEStatus.CHARGING,
        current_a=0.0,
        power_kw=0.0,
        soc_pct=40.0,
        target_soc_pct=80.0,
        departure_minutes=240,
        priority=1,
        connected_vehicle=True,
    )
    res = lb.compute_allocations(base_load_a=60.0, evses=[urgent_ev, relaxed_ev], mode=AllocationMode.SOC_PRIORITY)
    assert res.allocations["evse-1"] > res.allocations["evse-2"]
    assert 60.0 + res.managed_ev_load_a <= 99.0


def test_evse_schedule_action_and_simulator():
    agent = VirtualEVSEAgent("evse-1", initial_connected=True, initial_soc_pct=35.0)
    agent.target_soc_pct = 90.0
    agent.departure_minutes = 30
    telem = agent._step_physics(2.0)
    assert telem.target_soc_pct == 90.0
    assert telem.departure_minutes == 30
    agent._client.disconnect()

    client = TestClient(app)
    res = client.post(
        "/api/evse/evse-1/action",
        json={"action": "set_schedule", "target_soc_pct": 90.0, "departure_minutes": 30},
    )
    assert res.status_code == 200
    assert res.json()["payload"]["departure_minutes"] == 30


def test_edge_hw_payload_and_monitoring_configs():
    payload = build_telemetry_payload("evse-1", current_a=16.0, soc_pct=50.0, allocated_limit_a=16.0)
    assert payload["evse_id"] == "evse-1"
    assert payload["status"] == "charging"
    assert payload["current_a"] == 16.0

    prom_cfg = (ROOT / "infra" / "monitoring" / "prometheus.yml").read_text(encoding="utf-8")
    assert "/metrics" in prom_cfg

    grafana_cfg = json.loads((ROOT / "infra" / "monitoring" / "grafana-dashboard.json").read_text(encoding="utf-8"))
    assert len(grafana_cfg["panels"]) >= 5
