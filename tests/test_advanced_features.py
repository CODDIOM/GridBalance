"""Tests for CC/CV BMS taper headroom reclamation, live base-load slider, and demo reset."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.load_balancer import LoadBalancer
from backend.main import app
from shared.config import bms_taper_cap_a
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry

ROOT = Path(__file__).resolve().parent.parent


def test_bms_cc_cv_taper_curve():
    assert bms_taper_cap_a(50.0) == 32.0
    assert bms_taper_cap_a(80.0) == 32.0
    assert bms_taper_cap_a(90.0) == 19.0
    assert bms_taper_cap_a(100.0) == 6.0


def test_load_balancer_reclaims_bms_taper_headroom():
    lb = LoadBalancer()
    # 55 A base -> 44 A headroom. evse-1 at 30% SoC (cap 32 A), evse-2 at 95% SoC (cap 12.5 A).
    # Without taper reclamation, Equal split would give 22 A each (wasting 9.5 A on evse-2).
    # With taper reclamation, evse-2 is capped at 12.5 A and evse-1 receives 31.5 A!
    evses = [
        EVSETelemetry(
            evse_id="evse-1",
            status=EVSEStatus.CHARGING,
            current_a=0.0,
            power_kw=0.0,
            soc_pct=30.0,
            allocated_limit_a=32.0,
            connected_vehicle=True,
        ),
        EVSETelemetry(
            evse_id="evse-2",
            status=EVSEStatus.CHARGING,
            current_a=0.0,
            power_kw=0.0,
            soc_pct=95.0,
            allocated_limit_a=32.0,
            connected_vehicle=True,
        ),
    ]
    res = lb.compute_allocations(base_load_a=55.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.allocations["evse-2"] <= 12.5
    assert res.allocations["evse-1"] >= 31.0
    assert 55.0 + res.managed_ev_load_a <= 99.0


def test_base_load_and_reset_demo_endpoints():
    client = TestClient(app)

    res = client.post("/api/sim/base-load", json={"base_load_a": 70.0})
    assert res.status_code == 200
    assert res.json()["base_load_a"] == 70.0

    reset_res = client.post("/api/reset-demo")
    assert reset_res.status_code == 200
    assert reset_res.json()["status"] == "reset"

    snap = client.get("/api/snapshot").json()
    assert snap["total_energy_kwh"] == 0.0


def test_demo_sim_has_base_load_and_reset_parity():
    demo_js = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "/api/sim/base-load" in demo_js
    assert "/api/reset-demo" in demo_js
    assert "bmsCap" in demo_js
    assert 'id="base-slider"' in index_html


def test_daily_24h_cycle_and_vip_priority_and_print_css():
    client = TestClient(app)

    sc_res = client.post("/api/scenario", json={"scenario": "daily_24h_cycle"})
    assert sc_res.status_code == 200
    assert sc_res.json()["scenario"] == "daily_24h_cycle"

    prio_res = client.post("/api/evse/evse-1/action", json={"action": "set_priority", "priority": 3})
    assert prio_res.status_code == 200
    snap = client.get("/api/snapshot").json()
    ev1 = next(e for e in snap["evses"] if e["evse_id"] == "evse-1")
    assert ev1["priority"] == 3

    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo_js = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    assert "@media print" in css
    assert "daily_24h_cycle" in index_html
    assert "daily_24h_cycle" in demo_js
    assert "set_priority" in demo_js


def test_real_campus_dataset_and_custom_csv_replay():
    client = TestClient(app)

    sc_res = client.post("/api/scenario", json={"scenario": "real_data_replay"})
    assert sc_res.status_code == 200
    assert sc_res.json()["scenario"] == "real_data_replay"

    custom_res = client.post(
        "/api/dataset/replay",
        json={
            "samples": [
                {"base_load_a": 32.5, "solar_a": 10.0, "evs_connected": 3},
                {"base_load_a": 61.0, "solar_a": 0.0, "evs_connected": 3},
            ]
        },
    )
    assert custom_res.status_code == 200
    assert custom_res.json()["count"] == 2

    snap = client.get("/api/snapshot").json()
    assert snap["base_load_a"] == 32.5
    assert snap["solar_generation_a"] == 10.0
    assert snap["managed_total_a"] <= 99.0

    # Uploaded rows are clamped to the house load envelope, so a bad CSV cannot inject extreme values.
    clamped = client.post(
        "/api/dataset/replay",
        json={"samples": [{"base_load_a": 9999, "solar_a": -5, "evs_connected": 99}]},
    )
    assert clamped.json()["count"] == 1
    clamped_snap = client.get("/api/snapshot").json()
    assert clamped_snap["base_load_a"] == 90.0
    assert clamped_snap["solar_generation_a"] == 0.0

    demo_js = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    assert "CAMPUS_DATASET" in demo_js
    assert "/api/dataset/replay" in demo_js

    # Restore default state for subsequent tests
    client.post("/api/scenario", json={"scenario": "daytime_peak"})
    client.post("/api/solar", json={"solar_generation_a": 0.0})


def test_kaggle_csv_auto_converter_present():
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    assert "parseSmartMeterCSV" in audit_js
    assert "global_active_power" in audit_js
    assert "ac_power" in audit_js
    sample_csv = ROOT / "data" / "sample_kaggle_smart_meter.csv"
    assert sample_csv.exists()
    assert "Global_active_power" in sample_csv.read_text(encoding="utf-8")
