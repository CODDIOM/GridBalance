"""Regression tests for multi-site safety limits, alert/session hygiene, and version/demo parity."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import textwrap
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.load_balancer import LoadBalancer
from backend.main import app
from backend.whatif_engine import simulate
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


def test_evse_actions_and_remote_start_keep_local_state_in_sync() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        soc_res = client.post("/api/evse/evse-1/action", json={"action": "set_soc", "soc_pct": 150.0})
        assert soc_res.status_code == 200
        assert soc_res.json()["payload"]["soc_pct"] == 100.0
        assert core.evses["evse-1"].soc_pct == 100.0

        v2g = client.post(
            "/api/evse/evse-2/action",
            json={"action": "set_v2g", "v2g_enabled": True, "v2g_discharge_a": 25.0},
        )
        assert v2g.status_code == 200
        assert v2g.json()["payload"]["v2g_discharge_a"] == 16.0
        assert core.evses["evse-2"].v2g_enabled is True
        assert core.evses["evse-2"].v2g_discharge_a == 16.0

        off = client.post(
            "/api/evse/evse-2/action",
            json={"action": "set_v2g", "v2g_enabled": False, "v2g_discharge_a": 10.0},
        )
        assert off.json()["payload"]["v2g_discharge_a"] == 0.0
        assert core.evses["evse-2"].v2g_enabled is False
        assert core.evses["evse-2"].v2g_discharge_a == 0.0

        assert core.evses["evse-3"].connected_vehicle is False
        rs = client.post("/api/evse/evse-3/remote-start", json={"idTag": "RFID-1", "connectorId": 1})
        assert rs.status_code == 200
        assert core.evses["evse-3"].connected_vehicle is True
    finally:
        core.db.close()
        app.state.core = prev_core


def test_active_site_reporting_copilot_and_whatif_use_site_limit() -> None:
    from backend.agent_copilot import answer as copilot_answer

    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        core.db.upsert_site("site2", "Substation B", 150.0, 2.0)
        core.activate_site("site2", 150.0, 2.0)
        core.base_load_a = 30.0
        sites = client.get("/api/sites").json()
        site2 = next(s for s in sites if s["site_id"] == "site2")
        assert site2["feeder_limit_a"] == 150.0
        assert site2["effective_feeder_limit_a"] == 150.0
        assert site2["safety_margin_a"] == 2.0

        core.transformer_temp_c = 85.0
        site2_derated = next(s for s in client.get("/api/sites").json() if s["site_id"] == "site2")
        assert site2_derated["feeder_limit_a"] == 150.0
        assert site2_derated["effective_feeder_limit_a"] == 130.0
        core.transformer_temp_c = 45.0

        audit = client.get("/api/export/audit").json()
        assert audit["site_config"]["site_id"] == "site2"
        assert audit["site_config"]["feeder_limit_a"] == 150.0
        assert audit["site_config"]["safety_margin_a"] == 2.0
        metrics = client.get("/metrics").text
        assert "gridbalance_feeder_limit_a 150.00" in metrics

        sim = simulate(core, {"cap_a": 140.0})
        assert sim["scenario"]["cap_a"] == 140.0
        assert sim["after"]["effective_limit_a"] == 140.0
        safety = copilot_answer(core, "show me the safety limits")
        assert safety["facts"]["feeder_limit_a"] == 150.0
        assert safety["facts"]["agent_hard_cap_a"] == 99.0

        core.db.upsert_site("mini", "Mini Site", 32.0, 1.0)
        core.activate_site("mini", 32.0, 1.0)
        low_sim = simulate(core, {"cap_a": 90.0})
        assert low_sim["scenario"]["cap_a"] == 32.0
        low_safety = copilot_answer(core, "show me the safety limits")
        assert low_safety["facts"]["feeder_limit_a"] == 32.0
        assert low_safety["facts"]["agent_hard_cap_a"] == 32.0
    finally:
        core.db.close()
        app.state.core = prev_core


def test_static_demo_site_margin_and_ocpp_validation_parity() -> None:
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    for needle in ('"/api/config"', '"/api/snapshot"', "demoSafetyMargin", "applyDemoOcppSetVariables"):
        assert needle in demo, needle
    if shutil.which("node") is None:
        return
    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String,
        }};
        vm.createContext(ctx);
        for (const file of ["demo-state.js", "agent-rules.js", "agent-copilot.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        const H = ctx.window.GridBalanceDemoHelpers;
        const st = H.createDemoState();
        const ok = H.applyDemoOcppSetVariables(
          st, "/api/evse/evse-1/ocpp201/set-variables?variable=MaxCurrentA&value=24.0", null
        );
        const bad = H.applyDemoOcppSetVariables(
          st, "/api/evse/evse-1/ocpp201/set-variables?variable=MaxCurrentA&value=40.0", null
        );
        const invalid = H.applyDemoOcppSetVariables(
          st, "/api/evse/evse-1/ocpp201/set-variables?variable=MaxCurrentA&value=abc", null
        );
        H.activateDemoSite(st, "site2", null);
        const sites = H.demoSitesList(st);
        const cfg = H.demoConfig(st, "v");
        const rules = ctx.window.GridBalanceAgentRules;
        const base = {{ ...st, baseLoadA: 50, solarA: 0, tempC: 45, voltageV: 400 }};
        const tight = rules.simulatePlan({{ ...base, safetyMarginA: 4.0 }}, {{}});
        const normal = rules.simulatePlan({{ ...base, safetyMarginA: 1.0 }}, {{}});
        const safety = ctx.window.GridBalanceAgentCopilot.answer(base, "show me the safety limits");
        const trSafety = ctx.window.GridBalanceAgentCopilot.answer(base, "güvenlik limitleri nedir");
        console.log(JSON.stringify({{
          okStatus: ok.status,
          okLimit: st.evses[0].allocated_limit_a,
          okValue: ok.body.payload.setVariableResult[0].attributeValue,
          badStatus: bad.status,
          invalidStatus: invalid.status,
          advisory: st.evses[0].allocated_limit_a,
          site2: [st.feederLimitA, st.safetyMarginA],
          list: sites.map((s) => [s.site_id, s.feeder_limit_a, s.safety_margin_a, s.active]),
          cfg: [cfg.feeder_limit_a, cfg.safety_margin_a, cfg.version],
          headroomDelta: Number((normal.before.headroom_a - tight.before.headroom_a).toFixed(2)),
          safetyFacts: safety.facts,
          trFacts: trSafety.facts,
        }}));
        """
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    payload = json.loads(out)
    assert payload["okStatus"] == 200 and payload["okValue"] == "24.0"
    assert payload["okLimit"] == 24.0 and payload["advisory"] == 24.0
    assert payload["badStatus"] == 400 and payload["invalidStatus"] == 400
    assert payload["site2"] == [160.0, 2.0]
    assert payload["list"][1] == ["site2", 160.0, 2.0, True]
    assert payload["cfg"] == [160.0, 2.0, "v"]
    assert payload["headroomDelta"] == 3.0
    assert payload["safetyFacts"]["feeder_limit_a"] == 160
    assert payload["safetyFacts"]["agent_hard_cap_a"] == 99
    assert payload["trFacts"]["agent_hard_cap_a"] == 99


def test_sim_actions_mirror_state_without_live_mqtt() -> None:
    core = ControlCoreState(db_path=":memory:")
    try:
        assert core.mqtt is None
        core._send_sim_action({"type": "set_base_load", "base_load_a": 250.0})
        assert core.base_load_a == 200.0

        core._send_sim_action({"type": "set_sim_speed", "speed_multiplier": 50.0, "paused": True})
        assert core.sim_speed_multiplier == 10.0 and core.sim_paused is True

        core.evses["evse-4"].status = EVSEStatus.IDLE
        core._send_sim_action({"type": "plug", "evse_id": "evse-4", "soc_pct": 150.0})
        ev4 = core.evses["evse-4"]
        assert ev4.connected_vehicle is True and ev4.status == EVSEStatus.CHARGING and ev4.soc_pct == 95.0

        core._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        assert ev4.connected_vehicle is False and ev4.status == EVSEStatus.IDLE
        assert ev4.current_a == 0.0 and ev4.power_kw == 0.0

        core._send_sim_action({"type": "set_phase", "evse_id": "evse-2", "phases": 1, "assigned_phase": "L2"})
        core._send_sim_action({"type": "set_phase", "evse_id": "evse-2", "assigned_phase": "L9"})
        ev2 = core.evses["evse-2"]
        assert ev2.phases == 1 and ev2.assigned_phase == "L2"

        core._send_sim_action({"type": "set_priority", "evse_id": "evse-2", "priority": 9})
        assert ev2.priority == 5

        core._send_sim_action({"type": "set_v2g", "evse_id": "evse-2", "v2g_enabled": True, "v2g_discharge_a": 40.0})
        assert ev2.v2g_enabled is True and ev2.v2g_discharge_a == 16.0
        core._send_sim_action({"type": "set_v2g", "evse_id": "evse-2", "v2g_enabled": False, "v2g_discharge_a": 12.0})
        assert ev2.v2g_enabled is False and ev2.v2g_discharge_a == 0.0

        core._send_sim_action({"type": "set_schedule", "evse_id": "evse-2", "departure_minutes": 9999, "target_soc_pct": 5.0})
        assert ev2.departure_minutes == 1440 and ev2.target_soc_pct == 10.0

        core._send_sim_action({"type": "set_soc", "evse_id": "evse-2", "soc_pct": 120.0})
        assert ev2.soc_pct == 100.0

        ev3 = core.evses["evse-3"]
        ev3.connected_vehicle = True
        core._send_sim_action({"type": "fault", "evse_id": "evse-3"})
        assert ev3.status == EVSEStatus.OFFLINE and ev3.current_a == 0.0 and ev3.power_kw == 0.0
        core._send_sim_action({"type": "clear_fault", "evse_id": "evse-3"})
        assert ev3.status == EVSEStatus.CHARGING
    finally:
        core.db.close()


def test_virtual_evse_reports_offline_while_fault_is_latched() -> None:
    import time as _time

    from simulators.evse_agent import VirtualEVSEAgent

    agent = VirtualEVSEAgent("evse-1", initial_connected=True, initial_soc_pct=50.0)
    agent.allocated_limit_a = 16.0
    agent.last_command_ts = _time.monotonic()
    agent.fault_active = True
    faulted = agent._step_physics(2.0)
    assert faulted.status == EVSEStatus.OFFLINE and faulted.current_a == 0.0
    assert faulted.connected_vehicle is True

    agent.fault_active = False
    restored = agent._step_physics(2.0)
    assert restored.status == EVSEStatus.CHARGING and restored.current_a == 16.0


class _RecordingMqtt:
    """Minimal MQTT stand-in that records published simulator actions and commands."""

    connected = True

    def __init__(self) -> None:
        self.sim_actions: list[dict] = []
        self.commands: list = []

    def publish_sim_control(self, action: dict) -> None:
        self.sim_actions.append(action)

    def publish_evse_command(self, command) -> None:
        self.commands.append(command)


def test_soft_reset_restores_faulted_evse_and_notifies_edge() -> None:
    import time as _time

    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    mqtt = _RecordingMqtt()
    core.mqtt = mqtt  # type: ignore[assignment]
    app.state.core = core
    try:
        client = TestClient(app)
        ev2 = core.evses["evse-2"]
        ev2.connected_vehicle = True
        ev2.status = EVSEStatus.OFFLINE
        core.offline_detected_at["evse-2"] = _time.monotonic()

        res = client.post("/api/evse/evse-2/reset?reset_type=Soft")
        assert res.status_code == 200 and res.json()["ocpp"]["action"] == "Reset"
        assert {"type": "clear_fault", "evse_id": "evse-2"} in mqtt.sim_actions
        assert {"type": "reconnect", "evse_id": "evse-2"} in mqtt.sim_actions
        assert core.evses["evse-2"].status == EVSEStatus.CHARGING
        assert "evse-2" not in core.offline_detected_at
    finally:
        core.db.close()
        app.state.core = prev_core


def test_agent_reset_evse_notifies_virtual_edge() -> None:
    from backend.agent_actions import apply_action

    core = ControlCoreState(db_path=":memory:")
    mqtt = _RecordingMqtt()
    core.mqtt = mqtt  # type: ignore[assignment]
    try:
        ev2 = core.evses["evse-2"]
        ev2.connected_vehicle = True
        ev2.status = EVSEStatus.OFFLINE

        ok, _, detail = apply_action(core, {"kind": "reset_evse", "params": {"evse_id": "evse-2"}})
        assert ok and detail["evse_id"] == "evse-2"
        assert {"type": "clear_fault", "evse_id": "evse-2"} in mqtt.sim_actions
        assert {"type": "reconnect", "evse_id": "evse-2"} in mqtt.sim_actions
        assert core.evses["evse-2"].status == EVSEStatus.CHARGING
    finally:
        core.db.close()


def test_meter_telemetry_after_mirrored_surge_still_throttles() -> None:
    core = ControlCoreState(db_path=":memory:")
    try:
        for i in (1, 2, 3):
            ev = core.evses[f"evse-{i}"]
            ev.connected_vehicle = True
            ev.status = EVSEStatus.CHARGING
        core.base_load_a = 45.0
        core.run_control_cycle()
        assert core._last_allocations["evse-1"] == 18.0

        # A REST / scenario action mirrors the surge locally before meter telemetry arrives.
        core._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
        assert core._last_allocations["evse-1"] == 18.0

        # The meter confirms 60 A: the protective cycle must run and tighten every EVSE.
        core.on_meter_telemetry({"base_load_a": 60.0})
        assert core._last_allocations["evse-1"] == 13.0
    finally:
        core.db.close()


def test_database_serializes_concurrent_request_thread_reads() -> None:
    import threading

    core = ControlCoreState(db_path=":memory:")
    try:
        for i in range(10):
            core.add_alert("info", "t", f"seed {i}")
        errors: list[str] = []

        def worker(n: int) -> None:
            try:
                for _ in range(60):
                    core.db.list_sessions(limit=10)
                    core.db.verify_audit_chain()
                    core.db.recent_telemetry(limit=5)
                    core.db.agent_outcome_stats()
                    core.db.hit_rate_limit(f"key-{n}", 1000, 60)
            except Exception as exc:  # noqa: BLE001 - the test reports any thread failure
                errors.append(f"{type(exc).__name__}: {exc}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        assert core.db.ping() is True
    finally:
        core.db.close()


def test_sim_actions_ignore_malformed_payloads() -> None:
    from backend.sim_actions import apply_sim_action

    core = ControlCoreState(db_path=":memory:")
    try:
        ev1 = core.evses["evse-1"]
        before = (core.base_load_a, ev1.soc_pct, ev1.priority, ev1.v2g_discharge_a)
        for action in (
            {},
            {"type": None, "evse_id": "evse-1"},
            {"type": "set_base_load", "base_load_a": "not-a-number"},
            {"type": "set_priority", "evse_id": "evse-1", "priority": None},
            {"type": "set_soc", "evse_id": "unknown-9", "soc_pct": 50.0},
            {"type": "set_v2g", "evse_id": "evse-1", "v2g_enabled": True, "v2g_discharge_a": "bad"},
        ):
            apply_sim_action(core, action)
        assert (core.base_load_a, ev1.soc_pct, ev1.priority) == before[:3]
        assert ev1.v2g_discharge_a == 10.0
    finally:
        core.db.close()
