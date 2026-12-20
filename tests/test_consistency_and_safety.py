"""Regression tests for multi-site safety limits, alert/session hygiene, and version/demo parity."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.load_balancer import LoadBalancer
from backend.main import app
from shared.config import APP_VERSION, GRID_CONFIG
from shared.models import EVSEStatus

ROOT = Path(__file__).resolve().parent.parent


def test_derating_never_exceeds_low_rated_site_feeder_limit() -> None:
    low = LoadBalancer(replace(GRID_CONFIG, feeder_limit_a=32.0))
    assert low.effective_feeder_limit(45.0, 400.0) == 32.0
    assert low.effective_feeder_limit(95.0, 360.0) <= 32.0

    standard = LoadBalancer()
    assert standard.effective_feeder_limit(85.0, 400.0) == 80.0
    assert standard.effective_feeder_limit(45.0, 360.0) == 90.0


def test_active_site_limit_and_safety_margin_are_applied_everywhere() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        core.activate_site("site2", 150.0, 2.0)
        snap = core.run_control_cycle()
        assert snap.feeder_limit_a == 150.0
        assert snap.effective_feeder_limit_a == 150.0
        assert client.get("/api/health").json()["feeder_limit_a"] == 150.0
        cfg = client.get("/api/config").json()
        assert cfg["site_id"] == "site2"
        assert cfg["feeder_limit_a"] == 150.0

        # A 32 A site must stay <= 32 A even under maximum thermal/voltage derating.
        core.activate_site("mini", 32.0, 1.0)
        core.transformer_temp_c = 95.0
        core.voltage_v = 360.0
        low_snap = core.run_control_cycle()
        assert low_snap.feeder_limit_a == 32.0
        assert low_snap.effective_feeder_limit_a <= 32.0

        # POST /api/config must update the load balancer, not just the snapshot field.
        core.activate_site("site2", 150.0, 1.0)
        core.transformer_temp_c = 45.0
        core.voltage_v = 400.0
        core.base_load_a = 90.0
        ev = core.evses["evse-1"]
        ev.connected_vehicle = True
        ev.status = EVSEStatus.CHARGING
        core.run_control_cycle()
        assert core._last_allocations["evse-1"] == 32.0
        core.base_load_a = 140.0
        core.run_control_cycle()
        assert core._last_allocations["evse-1"] == 9.0
        upd = client.post("/api/config", json={"safety_margin_a": 4.0})
        assert upd.status_code == 200
        assert core.load_balancer.config.safety_margin_a == 4.0
        core.run_control_cycle()
        assert core._last_allocations["evse-1"] == 6.0
    finally:
        core.db.close()
        app.state.core = prev_core


def test_session_throttle_events_only_count_changed_evse() -> None:
    core = ControlCoreState(db_path=":memory:")
    try:
        core.base_load_a = 20.0
        for evse_id in ("evse-1", "evse-2"):
            ev = core.evses[evse_id]
            ev.connected_vehicle = True
            ev.status = EVSEStatus.CHARGING
            ev.current_a = 32.0
            ev.power_kw = 22.0
        core.run_control_cycle()

        calls: list[tuple[str, float, bool]] = []
        core.session_manager.update = lambda evse, limit, changed, rate: calls.append(  # type: ignore[method-assign]
            (evse.evse_id, limit, changed)
        )
        core.evses["evse-1"].manual_cap_a = 20.0
        core.run_control_cycle()
        by_id = {evse_id: (limit, changed) for evse_id, limit, changed in calls}
        assert by_id["evse-1"] == (20.0, True)
        assert by_id["evse-2"] == (32.0, False)
    finally:
        core.db.close()


def test_periodic_control_alerts_are_deduplicated() -> None:
    paused_core = ControlCoreState(db_path=":memory:")
    try:
        paused_core.base_load_a = 95.0
        for i in range(1, 4):
            ev = paused_core.evses[f"evse-{i}"]
            ev.connected_vehicle = True
            ev.status = EVSEStatus.CHARGING
        for _ in range(3):
            paused_core.run_control_cycle()
        assert sum(1 for a in paused_core.alerts if a.source == "load-balancer") == 1
    finally:
        paused_core.db.close()

    imbalance_core = ControlCoreState(db_path=":memory:")
    try:
        imbalance_core.base_load_a = 20.0
        ev = imbalance_core.evses["evse-1"]
        ev.connected_vehicle = True
        ev.status = EVSEStatus.CHARGING
        ev.phases = 1
        ev.assigned_phase = "L1"
        ev.current_a = 32.0
        for _ in range(3):
            imbalance_core.run_control_cycle()
        assert sum(1 for a in imbalance_core.alerts if a.source == "phase-monitor") == 1
    finally:
        imbalance_core.db.close()


def test_every_system_endpoint_reports_app_version() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        paths = [
            "/api/health",
            "/api/health/ready",
            "/api/summary",
            "/api/analytics/efficiency",
            "/api/system/overview",
            "/api/system/endpoints",
            "/api/system/kpis",
            "/api/system/report",
            "/api/system/timeline",
            "/api/export/ocpp",
            "/api/export/config",
            "/api/benchmark",
        ]
        for path in paths:
            res = client.get(path)
            assert res.status_code == 200, path
            assert res.json()["version"] == APP_VERSION, path
    finally:
        app.state.core = prev_core


def test_static_demo_version_endpoints_and_migrations_match_backend() -> None:
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert f'const DEMO_VERSION = "{APP_VERSION}";' in demo
    assert f"?v={APP_VERSION}" in html
    assert not re.search(r'(?<![A-Za-z])version:\s*"3\.', demo)

    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path=":memory:")
    try:
        client = TestClient(app)
        backend_eps = client.get("/api/system/endpoints").json()["endpoints"]
        backend_migrations = [m["name"] for m in client.get("/api/schema/migrations").json()["migrations"]]
    finally:
        app.state.core = prev_core

    endpoint_line = next(line for line in demo.splitlines() if 'url === "/api/system/endpoints"' in line)
    match = re.search(r"endpoints:\s*\[(.*?)\]", endpoint_line)
    assert match is not None
    assert re.findall(r'"([^"]+)"', match.group(1)) == backend_eps

    migration_line = next(line for line in demo.splitlines() if 'url === "/api/schema/migrations"' in line)
    assert re.findall(r'name: "([^"]+)"', migration_line) == backend_migrations
