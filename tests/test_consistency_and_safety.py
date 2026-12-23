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
        def _capture(evse, new_limit: float, changed: bool, tariff_rate_tl: float) -> None:
            calls.append((evse.evse_id, new_limit, changed))

        core.session_manager.update = _capture  # type: ignore[method-assign]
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
            {"type": "set_base_load", "base_load_a": float("nan")},
            {"type": "set_priority", "evse_id": "evse-1", "priority": None},
            {"type": "set_soc", "evse_id": "unknown-9", "soc_pct": 50.0},
            {"type": "set_v2g", "evse_id": "evse-1", "v2g_enabled": True, "v2g_discharge_a": "bad"},
        ):
            apply_sim_action(core, action)
        assert (core.base_load_a, ev1.soc_pct, ev1.priority) == before[:3]
        assert ev1.v2g_discharge_a == 10.0

        # Malformed meter frames cannot inject NaN, negative or extreme house loads.
        for bad in (float("nan"), float("inf"), "nan"):
            core.on_meter_telemetry({"base_load_a": bad})
        assert core.base_load_a == before[0]
        core.on_meter_telemetry({"base_load_a": -40.0})
        assert core.base_load_a == 0.0
        core.on_meter_telemetry({"base_load_a": 1e9})
        assert core.base_load_a == 200.0

        # Malformed alert frames are coerced to strings instead of raising ValidationError.
        core.on_alert({"severity": "critical", "source": ["x"], "message": {"a": 1}})
        assert core.alerts[0].severity == "critical" and core.alerts[0].source == "['x']"
        core.on_alert("not-a-dict")  # type: ignore[arg-type]
        assert core.alerts[0].severity == "info"
    finally:
        core.db.close()


def test_evse_action_payload_matches_clamped_state() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        sched = client.post(
            "/api/evse/evse-1/action",
            json={"action": "set_schedule", "target_soc_pct": 5.0, "departure_minutes": 9999},
        ).json()["payload"]
        assert sched["target_soc_pct"] == 10.0 and sched["departure_minutes"] == 1440
        assert core.evses["evse-1"].target_soc_pct == 10.0
        assert core.evses["evse-1"].departure_minutes == 1440

        phase = client.post(
            "/api/evse/evse-2/action",
            json={"action": "set_phase", "phases": 2, "assigned_phase": "L9"},
        ).json()["payload"]
        assert phase["phases"] == 3 and "assigned_phase" not in phase
        assert core.evses["evse-2"].assigned_phase == "L1"

        prio = client.post("/api/evse/evse-1/action", json={"action": "set_priority", "priority": 9}).json()["payload"]
        assert prio["priority"] == 5 and core.evses["evse-1"].priority == 5

        plug = client.post("/api/evse/evse-4/action", json={"action": "plug", "soc_pct": 150.0}).json()["payload"]
        assert plug["soc_pct"] == 95.0 and core.evses["evse-4"].soc_pct == 95.0
        low = client.post("/api/evse/evse-4/action", json={"action": "plug", "soc_pct": 1.0}).json()["payload"]
        assert low["soc_pct"] == 5.0 and core.evses["evse-4"].soc_pct == 5.0

        soc = client.post("/api/evse/evse-1/action", json={"action": "set_soc", "soc_pct": 150.0}).json()["payload"]
        assert soc["soc_pct"] == 100.0 and core.evses["evse-1"].soc_pct == 100.0
    finally:
        core.db.close()
        app.state.core = prev_core


def test_static_demo_helpers_and_whatif_match_backend_limits() -> None:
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
        for (const file of ["demo-state.js", "agent-rules.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        const H = ctx.window.GridBalanceDemoHelpers;
        const rules = ctx.window.GridBalanceAgentRules;
        const st = H.createDemoState();
        const ev4 = st.evses[3];
        H.applyDemoEvseAction(ev4, {{ action: "disconnect" }}, null);
        const afterDisconnect = [ev4.status, ev4.current_a, ev4.power_kw];
        H.applyDemoEvseAction(ev4, {{ action: "reconnect" }}, null);
        const idleReconnect = [ev4.connected_vehicle, ev4.status];
        H.applyDemoEvseAction(ev4, {{ action: "plug", soc_pct: 150 }}, null);
        const plugged = [ev4.connected_vehicle, ev4.status, ev4.soc_pct];
        H.applyDemoEvseAction(ev4, {{ action: "plug", soc_pct: 1 }}, null);
        const lowSoc = ev4.soc_pct;
        const ev2 = st.evses[1];
        H.applyDemoEvseAction(ev2, {{ action: "set_phase", phases: 2, assigned_phase: "L9" }}, null);
        const badPhase = [ev2.phases, ev2.assigned_phase];
        H.applyDemoEvseAction(ev2, {{ action: "set_phase", phases: 1, assigned_phase: "L2" }}, null);
        const goodPhase = [ev2.phases, ev2.assigned_phase];
        H.applyDemoEvseAction(ev2, {{ action: "set_schedule", target_soc_pct: 5, departure_minutes: 9999 }}, null);
        const sched = [ev2.target_soc_pct, ev2.departure_minutes];
        H.applyDemoEvseAction(ev2, {{ action: "set_schedule", target_soc_pct: 80.26, departure_minutes: 22.9 }}, null);
        const schedRound = [ev2.target_soc_pct, ev2.departure_minutes];
        H.applyDemoEvseAction(ev2, {{ action: "set_priority", priority: 9 }}, null);
        const prioHigh = ev2.priority;
        H.applyDemoEvseAction(ev2, {{ action: "set_priority", priority: 0 }}, null);
        const prioLow = ev2.priority;
        H.applyDemoEvseAction(ev2, {{ action: "set_soc", soc_pct: 150 }}, null);
        const socHigh = ev2.soc_pct;
        H.applyDemoEvseAction(ev2, {{ action: "set_soc", soc_pct: -5 }}, null);
        const socLow = ev2.soc_pct;
        H.applyDemoEvseAction(ev2, {{ action: "set_v2g", v2g_enabled: true, v2g_discharge_a: 40 }}, null);
        const v2gOn = [ev2.v2g_enabled, ev2.v2g_discharge_a];
        H.applyDemoEvseAction(ev2, {{ action: "set_v2g", v2g_enabled: false, v2g_discharge_a: 12 }}, null);
        const v2gOff = [ev2.v2g_enabled, ev2.v2g_discharge_a];
        H.applyDemoEvseAction(ev2, {{ action: "fault" }}, null);
        const faulted = ev2.status;
        H.applyDemoEvseAction(ev2, {{ action: "clear_fault" }}, null);
        const healed = ev2.status;
        const capNeg = H.applyDemoEvseCap(st, "/api/evse/evse-1/cap?cap_a=-4", null);
        const capHigh = H.applyDemoEvseCap(st, "/api/evse/evse-1/cap?cap_a=99", null);
        const capBad = H.applyDemoEvseCap(st, "/api/evse/evse-1/cap?cap_a=abc", null);
        const capClear = H.applyDemoEvseCap(st, "/api/evse/evse-1/cap", null);
        const unknown = H.applyDemoEvseCap(st, "/api/evse/evse-9/cap?cap_a=12", null);
        const rates = H.applyDemoTariffUpdate(st.tariffRates, {{ peak: 0.01, bogus: 5 }});
        const clampChecks = [
          H.demoClampNumber(999, 360, 420, 400, 1),
          H.demoClampNumber(0, 5, 95, 45, 1),
          H.demoClampNumber("bad", 0, 10, 7, 1),
          H.demoClampNumber(16.26, 6, 32, 6, 1),
        ];
        const urgencyEv = {{ evse_id: "evse-1", soc_pct: 40, target_soc_pct: 90, departure_minutes: 30, priority: 1 }};
        const weights = [H.demoAllocWeight(urgencyEv, "soc_priority"), H.demoAllocWeight(urgencyEv, "equal")];
        const base = {{ ...st, baseLoadA: 60, solarA: 0, bessA: 0, tempC: 45, voltageV: 400, feederLimitA: 100, safetyMarginA: 1, mode: "soc_priority", bessSoc: 80,
          evses: [
            {{ evse_id: "evse-1", connected_vehicle: true, status: "charging", soc_pct: 40, target_soc_pct: 90, departure_minutes: 30, priority: 1, phases: 3, assigned_phase: "L1" }},
            {{ evse_id: "evse-2", connected_vehicle: true, status: "charging", soc_pct: 40, target_soc_pct: 80, departure_minutes: 240, priority: 1, phases: 3, assigned_phase: "L1" }},
          ] }};
        const urgent = rules.simulatePlan(base, {{}});
        const capEvses = base.evses.map((e) => (e.evse_id === "evse-1" ? {{ ...e, manual_cap_a: 16 }} : {{ ...e }}));
        const capped = rules.simulatePlan({{ ...base, baseLoadA: 30, mode: "equal", evses: capEvses }}, {{ bess_discharge_a: 15 }});
        console.log(JSON.stringify({{
          afterDisconnect, idleReconnect, plugged, lowSoc, badPhase, goodPhase, sched, schedRound,
          prioHigh, prioLow, socHigh, socLow, v2gOn, v2gOff, faulted, healed,
          capNeg: [capNeg.status, capNeg.body.manual_cap_a],
          capHigh: [capHigh.status, capHigh.body.manual_cap_a],
          capBad: capBad.status,
          capClear: [capClear.status, capClear.body.manual_cap_a],
          unknown: unknown.status,
          tariff: [rates.peak, rates.bogus],
          clampChecks, weights,
          urgentAlloc: [urgent.after.allocations["evse-1"], urgent.after.allocations["evse-2"]],
          cappedAlloc: [capped.after.allocations["evse-1"], capped.after.allocations["evse-2"]],
          bessSoc: capped.after.bess_soc_after_1h_pct,
        }}));
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert payload["afterDisconnect"] == ["offline", 0, 0]
    assert payload["idleReconnect"] == [False, "idle"]
    assert payload["plugged"] == [True, "charging", 95.0] and payload["lowSoc"] == 5.0
    assert payload["badPhase"] == [3, "L1"] and payload["goodPhase"] == [1, "L2"]
    assert payload["sched"] == [10.0, 1440] and payload["schedRound"] == [80.3, 22]
    assert payload["prioHigh"] == 5 and payload["prioLow"] == 1
    assert payload["socHigh"] == 100.0 and payload["socLow"] == 0.0
    assert payload["v2gOn"] == [True, 16.0] and payload["v2gOff"] == [False, 0.0]
    assert payload["faulted"] == "offline" and payload["healed"] == "charging"
    assert payload["capNeg"] == [200, 6.0] and payload["capHigh"] == [200, 32.0]
    assert payload["capBad"] == 400 and payload["capClear"] == [200, None] and payload["unknown"] == 404
    assert payload["tariff"] == [0.1, None]
    assert payload["clampChecks"] == [420, 5, 7, 16.3]
    assert payload["weights"] == [1690.0, 1.0]
    assert payload["urgentAlloc"][0] > payload["urgentAlloc"][1]
    assert payload["cappedAlloc"] == [16.0, 32.0]
    assert payload["bessSoc"] == 65.0


def test_static_demo_endpoint_clamps_match_backend() -> None:
    if shutil.which("node") is None:
        return
    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String, Response, setTimeout,
          location: {{ hostname: "localhost", protocol: "http:", search: "?demo=1" }},
          document: {{ addEventListener() {{}} }},
        }};
        ctx.window.fetch = () => Promise.reject(new Error("network disabled"));
        vm.createContext(ctx);
        for (const file of ["demo-state.js", "demo-sim.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        (async () => {{
          const f = (u, b) => ctx.window.fetch(u, b === undefined ? {{}} : {{ method: "POST", body: JSON.stringify(b) }});
          await f("/api/bess/auto?enabled=false");
          await f("/api/derating/auto?enabled=false");
          await f("/api/grid/voltage", {{ voltage_v: 999 }});
          await f("/api/derating", {{ transformer_temp_c: 999 }});
          await f("/api/solar", {{ solar_generation_a: 999 }});
          await f("/api/bess", {{ bess_discharge_a: 999, bess_soc_pct: 150 }});
          await f("/api/tariff/spot", {{ spot_price_tl: 99.999 }});
          await f("/api/evse/evse-1/action", {{ action: "set_soc", soc_pct: 100 }});
          const snap = await (await f("/api/snapshot")).json();
          const bill = await (await f("/api/billing")).json();
          const epdk = await (await f("/api/tariffs/epdk")).json();
          const cfg = await (await f("/api/config", {{ safety_margin_a: 99, tariff_rates: {{ peak: 0.01, bogus: 5 }} }})).json();
          const capNeg = await (await f("/api/evse/evse-1/cap?cap_a=-4")).json();
          const capBad = await f("/api/evse/evse-1/cap?cap_a=abc");
          const sessions = await (await f("/api/sessions")).json();
          const activeRow = sessions.find((r) => r.status === "active");
          const activeCostMatch = !activeRow || Math.abs(activeRow.cost_tl - Number((activeRow.energy_kwh * 25).toFixed(2))) < 0.05;
          const speedRes = await (await f("/api/sim/speed", {{ speed_multiplier: 99, paused: true }})).json();
          const cfgSpeed = await (await f("/api/config")).json();
          const scenarioRes = await (await f("/api/scenario", {{ scenario: "hvac_surge" }})).json();
          const afterScenario = (await (await f("/api/snapshot")).json()).evses.map((e) => [e.evse_id, e.soc_pct, e.connected_vehicle]);
          const resetRes = await (await f("/api/reset-demo")).json();
          const ev1 = snap.evses.find((e) => e.evse_id === "evse-1");
          console.log(JSON.stringify({{
            voltage: snap.voltage_v, temp: snap.transformer_temp_c, solar: snap.solar_generation_a,
            bess: snap.bess_discharge_a, bessSoc: snap.bess_soc_pct, spot: snap.tariff_rate_per_kwh,
            ev1Status: ev1.status, ev1Current: ev1.current_a, ev1Limit: ev1.allocated_limit_a,
            billTier: bill.tariff_tier, billRate: bill.tariff_rate_per_kwh, billCost: bill.total_session_cost_tl,
            billEnergy: bill.per_evse["evse-1"].energy_kwh, e1sessions: bill.per_evse["evse-1"].sessions,
            epdkTier: epdk.active_tier, epdkRate: epdk.active_rate_tl_per_kwh, epdkSavings: epdk.peak_vs_off_peak_savings_pct,
            margin: cfg.safety_margin_a, rates: cfg.tariff_rates,
            capNeg: capNeg.manual_cap_a, capBad: capBad.status,
            speed: [speedRes.speed_multiplier, speedRes.paused, cfgSpeed.sim_speed_multiplier, cfgSpeed.sim_paused],
                            scenario: [scenarioRes.scenario, afterScenario], reset: resetRes.status, activeCostMatch,
          }}));
        }})();
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert payload["voltage"] == 420.0 and payload["temp"] == 105.0
    assert payload["solar"] == 40.0 and payload["bess"] == 20.0 and payload["bessSoc"] == 100.0
    assert payload["spot"] == 25.0
    assert payload["ev1Status"] == "full" and payload["ev1Current"] == 0 and payload["ev1Limit"] == 0
    assert payload["billTier"] == "spot" and payload["billRate"] == 25.0
    assert payload["billCost"] >= 110.9 and payload["billEnergy"] > 0 and payload["e1sessions"] >= 1
    assert payload["epdkTier"] == "spot" and payload["epdkRate"] == 25.0 and payload["epdkSavings"] == 62.2
    assert payload["margin"] == 15.0
    assert payload["rates"] == {"off_peak": 1.85, "standard": 3.2, "peak": 0.1}
    assert payload["capNeg"] == 6.0 and payload["capBad"] == 400
    assert payload["speed"] == [10.0, True, 10.0, True]
    assert payload["scenario"][0] == "hvac_surge"
    assert payload["scenario"][1] == [["evse-1", 30.0, True], ["evse-2", 50.0, True], ["evse-3", 70.0, True], ["evse-4", 50.0, False]]
    assert payload["reset"] == "reset"
    assert payload["activeCostMatch"] is True


def test_overview_and_report_advance_one_control_cycle() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        for path in (
            "/api/system/overview",
            "/api/system/report",
            "/api/analytics/efficiency",
            "/api/system/kpis",
            "/api/summary",
        ):
            before = core.kpis.total_cycles
            res = client.get(path)
            assert res.status_code == 200, path
            assert core.kpis.total_cycles == before + 1, path
    finally:
        core.db.close()
        app.state.core = prev_core


def test_efficiency_and_timeline_use_live_analytics_and_site_limits() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        core.base_load_a = 40.0
        core.evses["evse-1"].connected_vehicle = True
        core.evses["evse-1"].status = EVSEStatus.CHARGING
        eff = client.get("/api/analytics/efficiency").json()
        analytics = client.get("/api/analytics").json()
        assert eff["load_factor_pct"] == analytics["feeder_load_factor_pct"] > 0.0

        core.tariff_rates["peak"] = 6.0
        eff_rate = client.get("/api/analytics/efficiency").json()
        assert eff_rate["epdk_peak_savings_pct"] == 69.2

        core.db.upsert_site("mini", "Mini Site", 50.0, 2.0)
        core.activate_site("mini", 50.0, 2.0)
        timeline = client.get("/api/system/timeline").json()
        first = timeline["timeline"][0]
        assert first["hour"] == "00:00"
        assert first["recommended_ev_cap_a"] == 28.6
    finally:
        core.db.close()
        app.state.core = prev_core


def test_demo_summary_efficiency_forecast_timeline_and_v2g_match_backend() -> None:
    if shutil.which("node") is None:
        return
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        backend = {
            "summary_keys": sorted(client.get("/api/summary").json().keys()),
            "eff_keys": sorted(client.get("/api/analytics/efficiency").json().keys()),
            "overview_keys": sorted(client.get("/api/system/overview").json().keys()),
            "kpi_keys": sorted(client.get("/api/system/kpis").json().keys()),
            "report_keys": sorted(client.get("/api/system/report").json().keys()),
            "solar": client.get("/api/solar/forecast").json(),
            "timeline": client.get("/api/system/timeline").json(),
        }
    finally:
        core.db.close()
        app.state.core = prev_core

    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String, Response, setTimeout,
          location: {{ hostname: "localhost", protocol: "http:", search: "?demo=1" }},
          document: {{ addEventListener() {{}} }},
        }};
        ctx.window.fetch = () => Promise.reject(new Error("network disabled"));
        vm.createContext(ctx);
        for (const file of ["demo-state.js", "demo-sim.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        (async () => {{
          const f = (u, b) => ctx.window.fetch(u, b === undefined ? {{}} : {{ method: "POST", body: JSON.stringify(b) }});
          const j = async (u) => (await f(u)).json();
          const snap = await j("/api/snapshot");
          const summary = await j("/api/summary");
          const eff = await j("/api/analytics/efficiency");
          const overview = await j("/api/system/overview");
          const kpis = await j("/api/system/kpis");
          const report = await j("/api/system/report");
          const solar = await j("/api/solar/forecast");
          const timeline = await j("/api/system/timeline");
          const before = snap.evses.find((e) => e.evse_id === "evse-2").soc_pct;
          await f("/api/evse/evse-2/action", {{ action: "set_v2g", v2g_enabled: true, v2g_discharge_a: 16 }});
          const v2gSnap = await j("/api/snapshot");
          const ev2 = v2gSnap.evses.find((e) => e.evse_id === "evse-2");
          console.log(JSON.stringify({{
            summary_keys: Object.keys(summary).sort(),
            eff_keys: Object.keys(eff).sort(),
            overview_keys: Object.keys(overview).sort(),
            kpi_keys: Object.keys(kpis).sort(),
            report_keys: Object.keys(report).sort(),
            solar, timeline,
            snapshotEffMatch: eff.load_factor_pct === Number((summary.managed_total_a / Math.max(1, summary.effective_feeder_limit_a) * 100).toFixed(1)),
            v2g: [before, ev2.soc_pct, ev2.status, ev2.current_a, v2gSnap.v2g_total_a],
          }}));
        }})();
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert payload["summary_keys"] == backend["summary_keys"]
    assert payload["eff_keys"] == backend["eff_keys"]
    assert payload["overview_keys"] == backend["overview_keys"]
    assert payload["kpi_keys"] == backend["kpi_keys"]
    assert payload["report_keys"] == backend["report_keys"]
    assert payload["solar"] == backend["solar"]
    assert payload["timeline"] == backend["timeline"]
    assert payload["snapshotEffMatch"] is True
    assert 46.0 <= payload["v2g"][0] < 47.0
    assert 25.0 < payload["v2g"][1] < payload["v2g"][0]
    assert payload["v2g"][2] == "charging" and payload["v2g"][3] == 0
    assert payload["v2g"][4] == 16.0


def test_billing_reports_total_session_cost() -> None:
    from datetime import datetime, timezone
    from uuid import uuid4

    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        for evse_id, energy, cost in (("evse-1", 5.0, 16.0), ("evse-2", 2.5, 4.5)):
            core.db.upsert_session(
                {
                    "session_id": f"bill-{uuid4().hex[:6]}",
                    "evse_id": evse_id,
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "ended_at": None,
                    "energy_kwh": energy,
                    "cost_tl": cost,
                    "peak_current_a": 20.0,
                    "throttle_events": 0,
                    "status": "active",
                }
            )
        client = TestClient(app)
        bill = client.get("/api/billing").json()
        assert bill["total_session_cost_tl"] == 20.5
        assert bill["per_evse"]["evse-1"]["cost_tl"] == 16.0
        assert bill["per_evse"]["evse-2"]["sessions"] == 1
        assert bill["tariff_tier"] in ("off_peak", "standard", "peak", "spot")
    finally:
        core.db.close()
        app.state.core = prev_core


def test_demo_forecast_datasets_and_input_validation_match_backend() -> None:
    if shutil.which("node") is None:
        return
    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String, Response, setTimeout,
          location: {{ hostname: "localhost", protocol: "http:", search: "?demo=1" }},
          document: {{ addEventListener() {{}} }},
        }};
        ctx.window.fetch = () => Promise.reject(new Error("network disabled"));
        vm.createContext(ctx);
        for (const file of ["demo-state.js", "demo-sim.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        (async () => {{
          const f = (u, b) => ctx.window.fetch(u, b === undefined ? {{}} : {{ method: "POST", body: JSON.stringify(b) }});
          const fc = await (await f("/api/forecast")).json();
          const dsList = await (await f("/api/datasets")).json();
          const dsDetail = await (await f("/api/datasets/uci_kaggle_24h")).json();
          const dsIstanbul = await (await f("/api/datasets/istanbul_campus")).json();
          const dsUnknown = await (await f("/api/datasets/bogus")).json();
          await f("/api/mode", {{ mode: "equal" }});
          const badMode = await f("/api/mode", {{ mode: "bogus" }});
          const modeAfterBad = (await (await f("/api/snapshot")).json()).allocation_mode;
          const okMode = await (await f("/api/mode", {{ mode: "soc_priority" }})).json();
          const emptyScenario = await f("/api/scenario", {{ scenario: "  " }});
          const emptyDetail = (await emptyScenario.json()).detail;
          const missingScenario = await f("/api/scenario", {{}});
          const scRes = await (await f("/api/scenario", {{ scenario: " hvac_surge " }})).json();
          console.log(JSON.stringify({{
            fcKeys: Object.keys(fc).sort(), fcRisk: fc.congestion_risk, fcHeadroom: [fc.predicted_headroom_5m_a, fc.predicted_headroom_15m_a],
            dsNames: dsList.datasets.map((d) => [d.id, d.name, d.file]),
            detail: [dsDetail.dataset_id, dsDetail.samples.length, dsDetail.co2_factor_kg_per_kwh, Object.keys(dsDetail.samples[0]).sort()],
            istanbul: [Object.keys(dsIstanbul.ev_fleet).length, dsIstanbul.samples.length],
            unknown: dsUnknown.samples.length,
            badMode: [badMode.status, modeAfterBad],
            okMode: okMode.allocation_mode,
            emptyScenario: [emptyScenario.status, emptyDetail],
            missingScenario: missingScenario.status,
            scRes,
          }}));
        }})();
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert payload["fcKeys"] == [
        "congestion_risk",
        "current_net_base_a",
        "predicted_base_15m_a",
        "predicted_base_5m_a",
        "predicted_headroom_15m_a",
        "predicted_headroom_5m_a",
        "sample_count",
        "trend",
    ]
    assert payload["fcRisk"] in ("low", "medium", "high")
    assert all(h >= 0 for h in payload["fcHeadroom"])
    assert payload["dsNames"] == [
        ["istanbul_campus", "Istanbul Aydin Univ. Campus Feeder (24h)", "data/istanbul_campus_dataset.json"],
        ["uci_kaggle_24h", "UCI / Kaggle Electric Power + Solar Plant 1 (24h)", "data/uci_kaggle_24h.json"],
        ["smart_home_24h", "Kaggle Smart Home + Weather PV Cluster (24h)", "data/smart_home_24h.json"],
    ]
    assert payload["detail"] == ["uci_kaggle_24h", 12, 0.42, ["base_load_a", "evs_connected", "hour", "kw", "solar_a"]]
    assert payload["istanbul"] == [4, 24]
    assert payload["unknown"] == 24
    assert payload["badMode"] == [422, "equal"]
    assert payload["okMode"] == "soc_priority"
    assert payload["emptyScenario"] == [400, "scenario is required"]
    assert payload["missingScenario"] == 400
    assert payload["scRes"] == {"scenario": "hvac_surge"}


def test_demo_mutation_responses_match_backend_fields() -> None:
    if shutil.which("node") is None:
        return
    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String, Response, setTimeout,
          location: {{ hostname: "localhost", protocol: "http", search: "?demo=1" }},
          document: {{ addEventListener() {{}} }},
        }};
        ctx.window.fetch = () => Promise.reject(new Error("network disabled"));
        vm.createContext(ctx);
        for (const file of ["demo-state.js", "demo-sim.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        (async () => {{
          const p = async (u, b) => (await ctx.window.fetch(u, {{ method: "POST", body: JSON.stringify(b || {{}}) }})).json();
          const solar = await p("/api/solar", {{ solar_generation_a: 10 }});
          const bess = await p("/api/bess", {{ bess_discharge_a: 5, bess_soc_pct: 75 }});
          const deriv = await p("/api/derating", {{ transformer_temp_c: 85 }});
          const volt = await p("/api/grid/voltage", {{ voltage_v: 370 }});
          const spot = await p("/api/tariff/spot", {{ spot_price_tl: 6.75 }});
          const ab = await p("/api/bess/auto?enabled=true");
          const at = await p("/api/derating/auto?enabled=true");
          const fault = await p("/api/evse/evse-1/fault?active=true");
          const rs = await p("/api/evse/evse-2/remote-start", {{ idTag: "RFID-9", connectorId: 1 }});
          const rstop = await p("/api/evse/evse-2/remote-stop");
          const base = await p("/api/sim/base-load", {{ base_load_a: 50 }});
          await p("/api/evse/evse-4/action", {{ action: "set_phase", phases: 1 }});
          const ph = await p("/api/phases/auto-balance");
          const tg = await p("/api/evse/evse-1/trigger-meter");
          const gc = await p("/api/evse/evse-1/get-config");
          const un = await p("/api/evse/evse-1/unlock");
          const cc = await p("/api/evse/evse-1/clear-cache");
          const bulk = await p("/api/evses/bulk?action=plug");
          const av = await p("/api/evse/evse-2/availability?type=Inoperative");
          const replayEmpty = await p("/api/dataset/replay", {{ samples: [] }});
          const replayBad = await p("/api/dataset/replay", {{ samples: "x" }});
          const replayOk = await p("/api/dataset/replay", {{ samples: [{{ base_load_a: 30 }}, "bad"] }});
          const badPreset = ctx.window.fetch("/api/dataset/preset?name=bogus", {{ method: "POST" }});
          const okPreset = await p("/api/dataset/preset?name=smart_home_24h");
          const act = await p("/api/evse/evse-1/action", {{ action: "set_priority", priority: 9 }});
          const unknownEvse = await ctx.window.fetch("/api/evse/nope/action", {{ method: "POST", body: JSON.stringify({{ action: "plug" }}) }});
          const cleared = await (await ctx.window.fetch("/api/alerts", {{ method: "DELETE" }})).json();
          await ctx.window.fetch("/api/snapshot");
          const sites = await (await ctx.window.fetch("/api/sites")).json();
          const hist = await (await ctx.window.fetch("/api/history?limit=5")).json();
          const badSite = await ctx.window.fetch("/api/sites/nope/activate", {{ method: "POST" }});
          const actSite = await (await ctx.window.fetch("/api/sites/site2/activate", {{ method: "POST" }})).json();
          const dm = await (await ctx.window.fetch("/api/evse/evse-1/ocpp201")).json();
          const dmBad = await ctx.window.fetch("/api/evse/nope/ocpp201");
          const sec = await p("/api/evse/evse-1/ocpp201/security-event");
          const gv = await p("/api/evse/evse-1/ocpp201/get-variables");
          const nr = await p("/api/evse/evse-1/ocpp201/notify-report");
          const hb = await p("/api/evse/evse-1/ocpp201/heartbeat");
          const hist0 = await (await ctx.window.fetch("/api/history?limit=0")).json();
          const ocpp2 = await (await ctx.window.fetch("/api/evse/evse-2/ocpp")).json();
          const ocppNone = await (await ctx.window.fetch("/api/evse/nope/ocpp")).json();
          const tl2 = await (await ctx.window.fetch("/api/system/timeline")).json();
          const ready = await (await ctx.window.fetch("/api/health/ready")).json();
          const backups = await (await ctx.window.fetch("/api/system/backups")).json();
          const backupPost = await ctx.window.fetch("/api/system/backup", {{ method: "POST" }});
          const backupDetail = (await backupPost.json()).detail;
          const metricsText = await (await ctx.window.fetch("/metrics")).text();
          console.log(JSON.stringify({{
            solar, bess, deriv, volt, spot, ab, at, fault, rs, rstop, base, ph, tg, gc, un, cc, bulk, av, okPreset, act, cleared, sites, hist, actSite, dm, sec, gv, nr, hb, hist0, ocpp2, ocppNone, tl2, ready, backups, backupDetail, metricsText,
            replayEmpty, replayBad, replayOk,
            badPreset: (await badPreset).status,
            unknownEvse: unknownEvse.status,
            badSite: badSite.status,
            dmBad: dmBad.status,
            backupPost: backupPost.status,
          }}));
        }})();
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert payload["solar"] == {"solar_generation_a": 10.0}
    assert payload["bess"] == {"bess_discharge_a": 5.0, "bess_soc_pct": 75.0}
    assert payload["deriv"] == {"transformer_temp_c": 85.0, "effective_feeder_limit_a": 80.0}
    assert payload["volt"] == {"voltage_v": 370.0, "effective_feeder_limit_a": 74.0, "grid_quality_status": "sag_derating"}
    assert payload["spot"] == {"tariff_tier": "spot", "tariff_rate_per_kwh": 6.75}
    assert payload["ab"] == {"auto_bess_enabled": True}
    assert payload["at"] == {"auto_thermal_enabled": True}
    assert payload["fault"] == {"evse_id": "evse-1", "fault_active": True}
    assert payload["rs"]["status"] == "Accepted" and payload["rs"]["ocpp"]["action"] == "RemoteStartTransaction"
    assert payload["rstop"]["status"] == "Accepted" and payload["rstop"]["ocpp"]["action"] == "RemoteStopTransaction"
    assert payload["base"] == {"base_load_a": 50.0}
    assert isinstance(payload["ph"]["reassigned"], dict) and "evse-4" in payload["ph"]["reassigned"]
    assert payload["tg"]["status"] == "Accepted" and payload["tg"]["meter"]["requestedMessage"] == "MeterValues"
    assert payload["gc"]["status"] == "Accepted" and payload["gc"]["configuration"]["ChargeProfileMaxStackLevel"] == 3
    assert payload["un"] == {"status": "Unlocked", "evse_id": "evse-1", "connectorId": 1}
    assert payload["cc"] == {"status": "Accepted", "evse_id": "evse-1"}
    assert payload["bulk"] == {"action": "plug", "evse_count": 4}
    assert payload["av"] == {"status": "Accepted", "evse_id": "evse-2", "type": "Inoperative"}
    assert payload["replayEmpty"] == {"status": "empty", "count": 0}
    assert payload["replayBad"] == {"status": "empty", "count": 0}
    assert payload["replayOk"] == {"status": "replaying", "count": 1}
    assert payload["badPreset"] == 404
    assert payload["okPreset"] == {"status": "replaying", "dataset": "smart_home_24h", "count": 24}
    assert payload["act"]["status"] == "sent" and payload["act"]["payload"]["priority"] == 5
    assert payload["unknownEvse"] == 404
    assert payload["cleared"] == {"status": "cleared"}
    s1, s2 = payload["sites"]
    assert s1["site_id"] == "site1" and s1["active"] is True and s1["status"] == "online"
    assert s1["feeder_limit_a"] == 100.0 and 60.0 <= s1["effective_feeder_limit_a"] <= 80.0
    assert s1["managed_total_a"] >= 0.0 and isinstance(s1["active_evses"], int) and 0 <= s1["active_evses"] <= 4 and s1["v2g_total_a"] == 0.0
    assert s2["active"] is False and s2["effective_feeder_limit_a"] == 160.0 and s2["active_evses"] == 0
    assert 1 <= len(payload["hist"]) <= 5 and set(payload["hist"][0]) == {
        "timestamp",
        "allocation_mode",
        "base_load_a",
        "managed_ev_load_a",
        "managed_total_a",
        "unmanaged_total_a",
        "headroom_a",
    }
    assert payload["badSite"] == 404
    assert payload["actSite"] == {"status": "activated", "active_site_id": "site2", "feeder_limit_a": 160.0}
    assert payload["dmBad"] == 404 and payload["dm"]["protocol"] == "ocpp2.0.1" and "last_command" in payload["dm"]
    assert payload["sec"]["status"] == "Accepted" and payload["sec"]["protocol"] == "ocpp2.0.1"
    assert payload["sec"]["payload"]["type"] == "FirmwareUpdated"
    assert payload["gv"]["payload"]["getVariableResult"][0]["attributeStatus"] == "Accepted"
    assert payload["nr"]["payload"]["reportData"][0]["variable"]["name"] == "DeviceModelState"
    assert payload["hb"]["status"] == "Accepted" and payload["hb"]["payload"]["interval"] == 6
    assert 1 <= len(payload["hist0"]) <= 5
    assert payload["ocpp2"]["action"] == "ChangeAvailability" and payload["ocpp2"]["type"] == "Inoperative"
    assert payload["ocppNone"] == {"evse_id": "nope", "status": "no_command_dispatched_yet"}
    assert payload["tl2"]["count"] == 24 and payload["tl2"]["timeline"][0]["recommended_ev_cap_a"] == 96.0
    assert payload["ready"]["status"] == "ok" and payload["ready"]["checks"]["database"] is True
    assert payload["backups"] == {"configured": False, "directory": None, "backups": []}
    assert payload["backupPost"] == 400 and "not configured" in payload["backupDetail"]
    assert "gridbalance_up 1" in payload["metricsText"] and "gridbalance_total_cycles " in payload["metricsText"]


def test_demo_ai_endpoints_validate_query_and_match_forecast_shape() -> None:
    if shutil.which("node") is None:
        return
    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String, Response, setTimeout,
          location: {{ hostname: "localhost", protocol: "http", search: "?demo=1" }},
          document: {{ addEventListener() {{}} }},
        }};
        ctx.window.fetch = () => Promise.reject(new Error("network disabled"));
        vm.createContext(ctx);
        for (const file of ["ai-model.js", "ai-planner.js", "demo-state.js", "demo-sim.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        (async () => {{
          const badHour = await ctx.window.fetch("/api/ai/plan?hour=25");
          const badHourText = await ctx.window.fetch("/api/ai/plan?hour=abc");
          const badWin = await ctx.window.fetch("/api/ai/plan?window=../etc");
          const fc = await (await ctx.window.fetch("/api/ai/forecast?hour=8")).json();
          const plan = await (await ctx.window.fetch("/api/ai/plan?hour=17&window=overnight")).json();
          console.log(JSON.stringify({{
            badHour: badHour.status, badHourText: badHourText.status, badWin: badWin.status,
            fcKeys: Object.keys(fc).sort(), fcHour: fc.now_hour, slots: fc.slots.length,
            planHour: plan.now_hour, planSummary: Object.keys(plan.summary).length > 0,
          }}));
        }})();
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert payload["badHour"] == 422 and payload["badHourText"] == 422 and payload["badWin"] == 422
    assert payload["fcKeys"] == ["model", "now_hour", "slot_minutes", "slots"]
    assert payload["fcHour"] == 8.0 and payload["slots"] == 48
    assert payload["planHour"] == 17.0 and payload["planSummary"] is True


def test_db_list_limits_are_clamped() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        core.run_control_cycle()
        core.db.upsert_session(
            {
                "session_id": "lim-1",
                "evse_id": "evse-1",
                "started_at": "2030-01-01T00:00:00Z",
                "ended_at": None,
                "energy_kwh": 1.0,
                "cost_tl": 3.2,
                "peak_current_a": 16.0,
                "throttle_events": 0,
                "status": "completed",
            }
        )
        client = TestClient(app)
        for limit in ("-5", "0"):
            assert len(client.get(f"/api/history?limit={limit}").json()) == 1
            sessions = client.get(f"/api/sessions?limit={limit}").json()
            assert len(sessions) == 1 and sessions[0]["session_id"] == "lim-1"
        assert len(client.get("/api/history?limit=100000").json()) <= 500
        assert client.get("/api/export/csv?limit=-1").status_code == 200
        assert client.get("/api/sessions/export?limit=-1").status_code == 200
    finally:
        core.db.close()
        app.state.core = prev_core


def test_demo_and_backend_key_parity_for_support_endpoints() -> None:
    if shutil.which("node") is None:
        return
    paths = ["/api/health", "/api/billing", "/api/analytics", "/api/export/ocpp", "/api/agent/status", "/api/leader"]
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        backend = {p: sorted(client.get(p).json().keys()) for p in paths}
    finally:
        core.db.close()
        app.state.core = prev_core
    script = textwrap.dedent(
        f"""
        const fs = require("fs");
        const vm = require("vm");
        const ctx = {{
          window: {{}}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String, Response, setTimeout,
          location: {{ hostname: "localhost", protocol: "http", search: "?demo=1" }},
          document: {{ addEventListener() {{}} }},
        }};
        ctx.window.fetch = () => Promise.reject(new Error("network disabled"));
        vm.createContext(ctx);
        for (const file of ["ai-model.js", "ai-planner.js", "demo-state.js", "agent-rules.js", "agent-copilot.js", "agent-demo.js", "demo-sim.js"]) {{
          vm.runInContext(fs.readFileSync("{ROOT / "frontend"}" + "/" + file, "utf8"), ctx);
        }}
        (async () => {{
          const out = {{}};
          for (const p of {json.dumps(paths)}) {{
            const j = await (await ctx.window.fetch(p)).json();
            out[p] = {{ keys: Object.keys(j).sort(), sample: j }};
          }}
          console.log(JSON.stringify(out));
        }})();
        """
    )
    payload = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    for p in paths:
        assert payload[p]["keys"] == backend[p], p
    ocpp = payload["/api/export/ocpp"]["sample"]
    assert isinstance(ocpp["logs"], list) and ocpp["count"] == len(ocpp["logs"])
    analytics = payload["/api/analytics"]["sample"]
    assert analytics["kpis"]["exceedance_pct"] == 0.0 and analytics["total_energy_kwh"] >= 0.0
    agent = payload["/api/agent/status"]["sample"]
    assert agent["site_id"] == "site1" and agent["narration"]["status"] == "disabled"
    assert agent["near_misses"] == []
    assert "recent" not in agent["memory"]
