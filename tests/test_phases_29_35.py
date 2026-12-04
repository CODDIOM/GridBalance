"""Tests for Phases 29-35: Solar PV, BESS, Prometheus /metrics, router endpoints, API key guard."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app, state


def test_solar_pv_and_bess_increase_headroom():
    client = TestClient(app)
    state.base_load_a = 60.0
    state.solar_generation_a = 0.0
    state.bess_discharge_a = 0.0

    base_snap = client.get("/api/snapshot").json()
    assert base_snap["net_base_load_a"] == 60.0
    assert base_snap["headroom_a"] == 39.0

    # Add 10 A Solar PV + 10 A BESS -> net base drops to 40 A, headroom rises to 59 A
    s_res = client.post("/api/solar", json={"solar_generation_a": 10.0})
    assert s_res.status_code == 200
    assert s_res.json()["solar_generation_a"] == 10.0

    b_res = client.post("/api/bess", json={"bess_discharge_a": 10.0, "bess_soc_pct": 75.0})
    assert b_res.status_code == 200
    assert b_res.json()["bess_discharge_a"] == 10.0

    der_snap = client.get("/api/snapshot").json()
    assert der_snap["net_base_load_a"] == 40.0
    assert der_snap["headroom_a"] == 59.0
    assert der_snap["managed_total_a"] <= 99.0

    # Reset DERs
    client.post("/api/solar", json={"solar_generation_a": 0.0})
    client.post("/api/bess", json={"bess_discharge_a": 0.0})


def test_prometheus_metrics_endpoint():
    client = TestClient(app)
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    body = res.text
    assert "gridbalance_feeder_managed_a" in body
    assert "gridbalance_feeder_headroom_a" in body
    assert "gridbalance_solar_generation_a" in body
    assert "gridbalance_bess_discharge_a" in body
    assert "gridbalance_total_energy_kwh" in body


def test_optional_api_key_guard(monkeypatch):
    client = TestClient(app)
    monkeypatch.setenv("GRIDBALANCE_API_KEY", "secret-demo-key")

    # Read endpoints remain accessible
    assert client.get("/api/health").status_code == 200

    # Mutating endpoint without key -> 401
    unauth = client.post("/api/mode", json={"mode": "equal"})
    assert unauth.status_code == 401

    # Mutating endpoint with valid X-API-Key -> 200
    auth = client.post(
        "/api/mode",
        json={"mode": "equal"},
        headers={"X-API-Key": "secret-demo-key"},
    )
    assert auth.status_code == 200
