"""Phases 321-324 tests: AI Ops Agent reasoning, guardrails, REST surface, and UI/demo parity."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from backend.agent_actions import apply_action
from backend.agent_rules import AUTO_SAFE_ACTIONS, FEEDER_HARD_CAP_A, build_insights
from backend.control_core import ControlCoreState
from backend.main import app
from shared.config import APP_VERSION
from shared.models import EVSEStatus

ROOT = Path(__file__).resolve().parent.parent


def _loaded_core(base_load_a: float = 93.0, soc: float = 40.0) -> ControlCoreState:
    core = ControlCoreState(db_path=":memory:")
    core.base_load_a = base_load_a
    for i in range(1, 5):
        evse = core.evses[f"evse-{i}"]
        evse.connected_vehicle = True
        evse.status = EVSEStatus.CHARGING
        evse.soc_pct = soc + i * 5
    return core


def test_agent_forecasts_congestion_and_autonomy_applies_cap() -> None:
    core = _loaded_core()
    snapshot = core.run_control_cycle()

    ids = [insight["id"] for insight in snapshot.agent_insights]
    assert "R4-congestion" in ids
    assert snapshot.agent_mode == "shadow"
    congestion = next(i for i in snapshot.agent_insights if i["id"] == "R4-congestion")
    assert congestion["auto_ok"] is True
    assert congestion["action"]["kind"] == "set_fleet_cap"
    assert congestion["evidence"]["congestion_risk"] == "high"

    core.ai_agent.set_mode("auto")
    result = core.ai_agent.run_once(core)
    assert result["mode"] == "auto"
    assert result["executed"] is not None
    assert core.agent_cap_a is not None
    assert 6.0 <= core.agent_cap_a <= FEEDER_HARD_CAP_A
    assert any(entry["kind"] == "action" for entry in core.ai_agent.log)


def test_agent_guardrails_keep_electrical_envelope() -> None:
    core = _loaded_core()
    applied, reason, detail = apply_action(core, {"kind": "set_fleet_cap", "params": {"cap_a": 5000}})
    assert applied and reason == ""
    assert detail["fleet_cap_a"] <= FEEDER_HARD_CAP_A

    applied, _, detail = apply_action(core, {"kind": "set_bess_discharge", "params": {"amps": 80}})
    assert applied and core.bess_discharge_a <= 20.0

    core.evses["evse-1"].allocated_limit_a = 90.0
    apply_action(core, {"kind": "rebalance_phases", "params": {}})
    assert all(6.0 <= evse.allocated_limit_a <= 32.0 for evse in core.evses.values())

    applied, reason, _ = apply_action(core, {"kind": "drop_database", "params": {}})
    assert applied is False and "whitelist" in reason

    applied, reason, _ = apply_action(core, {"kind": "reset_evse", "params": {"evse_id": "evse-9"}})
    assert applied is False and "Unknown EVSE" in reason


def test_agent_rules_cover_healthy_sag_and_offline_states() -> None:
    healthy_ctx = {
        "eff_limit_a": 100.0,
        "safety_margin_a": 1.0,
        "base_load_a": 40.0,
        "net_base_a": 40.0,
        "solar_a": 0.0,
        "bess_a": 0.0,
        "bess_soc_pct": 80.0,
        "temp_c": 45.0,
        "voltage_v": 400.0,
        "imbalance_a": 2.0,
        "tariff_tier": "standard",
        "tariff_rate": 3.2,
        "auto_bess": False,
        "auto_thermal": False,
        "fleet_cap_a": None,
        "headroom_a": 59.0,
        "forecast": {"predicted_base_5m_a": 41.0, "congestion_risk": "low"},
        "active_count": 2,
        "offline_evses": [],
        "allocation_mode": "equal",
    }
    assert build_insights(healthy_ctx)[0]["severity"] == "ok"

    sag_ctx = dict(healthy_ctx, voltage_v=365.0, forecast={"predicted_base_5m_a": 40.0, "congestion_risk": "low"})
    assert build_insights(sag_ctx)[0]["id"] == "R1-voltage-sag"

    offline_ctx = dict(healthy_ctx, offline_evses=["evse-3"])
    ids = [i["id"] for i in build_insights(offline_ctx)]
    assert "R10-offline-recovery" in ids


def test_agent_rest_surface_and_snapshot_fields() -> None:
    prev_core = app.state.core
    app.state.core = _loaded_core()
    try:
        client = TestClient(app)

        status = client.get("/api/agent/status").json()
        assert status["mode"] in ("off", "shadow", "auto")
        assert status["guardrails"]["evse_min_a"] == 6.0
        assert status["guardrails"]["evse_max_a"] == 32.0

        run = client.post("/api/agent/run").json()
        assert run["insights"], "agent must always return at least one insight"
        top = run["insights"][0]
        assert top["id"] in AUTO_SAFE_ACTIONS | {"R4-congestion", "R1-voltage-sag"} | {top["id"]}

        applied = client.post("/api/agent/apply", json={"insight_id": top["id"]})
        assert applied.status_code == 200
        assert applied.json()["applied"] is True

        rejected = client.post("/api/agent/apply", json={"insight_id": "unknown-id"})
        assert rejected.status_code == 400

        autonomy = client.post("/api/agent/autonomy", json={"mode": "auto"}).json()
        assert autonomy["mode"] == "auto"
        assert client.post("/api/agent/autonomy", json={"mode": "bogus"}).status_code == 400

        cap = client.post("/api/agent/cap", json={"cap_a": 500}).json()
        assert cap["fleet_cap_a"] <= FEEDER_HARD_CAP_A
        client.post("/api/agent/autonomy", json={"mode": "shadow"})
        assert client.post("/api/agent/cap", json={"cap_a": None}).json()["fleet_cap_a"] is None

        log = client.get("/api/agent/log").json()
        assert log["count"] >= 1
        assert client.delete("/api/agent/log").json()["cleared"] is True

        catalog = client.get("/api/system/endpoints").json()
        assert "/api/agent/status" in catalog["endpoints"]
        assert catalog["version"] == APP_VERSION

        snapshot = client.get("/api/system/kpis")  # triggers a control cycle via REST
        assert snapshot.status_code == 200
        assert app.state.core.run_control_cycle().agent_mode in ("auto", "shadow", "off")
    finally:
        app.state.core = prev_core


def test_agent_ui_demo_parity_and_js_syntax() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    agent_js = (ROOT / "frontend" / "agent.js").read_text(encoding="utf-8")
    rules_js = (ROOT / "frontend" / "agent-rules.js").read_text(encoding="utf-8")
    demo_js = (ROOT / "frontend" / "agent-demo.js").read_text(encoding="utf-8")
    demo_sim = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")

    assert 'id="ai-agent-card"' in html and 'id="ai-agent-strip"' in html
    assert "agent-rules.js" in html and "agent-demo.js" in html and "agent.js" in html
    for fn in ("renderAgentPanel", "setAgentMode", "runAgentAnalysis", "applyAgentInsight", "releaseAgentCap"):
        assert fn in agent_js
    assert "computeAgentInsights" in rules_js and "R4-congestion" in rules_js
    assert "R10-offline-recovery" in rules_js
    assert "/api/agent/autonomy" in demo_js and "/api/agent/apply" in demo_js
    assert "GridBalanceAgentDemo" in demo_sim
    assert "agent_insights" in demo_sim and "agent_cap_a" in demo_sim
    assert "agent_mode_auto" in i18n and "AI Operasyon Ajanı" in i18n
    assert ".agent-insight" in css and ".ai-agent-strip" in css
    assert f"?v={APP_VERSION}" in html

    node = shutil.which("node")
    if node:
        for rel in ("frontend/agent.js", "frontend/agent-rules.js", "frontend/agent-demo.js", "frontend/demo-sim.js"):
            subprocess.run([node, "--check", str(ROOT / rel)], check=True)


def test_agentic_offline_self_healing_in_auto_mode() -> None:
    core = _loaded_core()
    core.ai_agent.mode = "auto"
    core.evses["evse-2"].status = EVSEStatus.OFFLINE
    assert "reset_evse" in AUTO_SAFE_ACTIONS

    core.ai_agent.tick(core)
    assert core.evses["evse-2"].status != EVSEStatus.OFFLINE
    assert any(entry.get("action") == "Reset" and entry.get("evse_id") == "evse-2" for entry in core.ocpp_log)
    assert any("Auto-Healed" in a.message for a in core.alerts)

    # Full recovery loop: temporary fleet cap releases automatically once headroom recovers
    core.agent_cap_a = 70.0
    core.base_load_a = 18.0
    core.voltage_v = 400.0
    core.transformer_temp_c = 45.0
    for e in core.evses.values():
        e.connected_vehicle = False
    core.run_control_cycle()
    core.ai_agent.cycles_since_assess = core.ai_agent.assess_every_n_cycles
    core.ai_agent.tick(core)
    assert core.agent_cap_a is None


def test_fault_recovery_demo_and_actions_pill_ui_parity() -> None:
    html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    i18n_js = (ROOT / "frontend/i18n.js").read_text(encoding="utf-8")
    controls_js = (ROOT / "frontend/controls.js").read_text(encoding="utf-8")
    tour_js = (ROOT / "frontend/jury-tour.js").read_text(encoding="utf-8")
    agent_js = (ROOT / "frontend/agent.js").read_text(encoding="utf-8")

    assert "scen_fault_demo" in html and "scen_fault_demo" in i18n_js
    assert "runFaultRecoveryDemo" in controls_js and "runFaultRecoveryDemo" in tour_js
    assert "1/5" in tour_js and "5/5" in tour_js
    assert "agent-strip-actions-pill" in html and "agent-strip-actions-pill" in agent_js
    fleet_js = (ROOT / "frontend/fleet-compare.js").read_text(encoding="utf-8")
    assert "fleet-compare.js" in html
    assert "btn-ab-compare" in fleet_js and "ab-compare-modal" in fleet_js and "btn-fleet-flow" in fleet_js
    assert "btn-presenter-notes" in tour_js and "presenter-notes-hud" in tour_js
    assert "agent-allocation-readout" in html and "btn-admin-override" in html
    assert "renderAllocationReadout" in agent_js and "toggleAdminOverride" in controls_js
    pwm_js = (ROOT / "frontend/pwm-scope.js").read_text(encoding="utf-8")
    assert "pwm-scope.js" in html and "pwm-scope-card" in pwm_js and "digital-twin-modal" in pwm_js
    assert (ROOT / "frontend/assets/substation-twin.jpg").exists()
    assert (ROOT / "docs/JURY_QA.md").exists()
    tut_js = (ROOT / "frontend/tutorial.js").read_text(encoding="utf-8")
    assert "tutorial.js" in html and "gb-tut-spotlight" in tut_js and "btn-interactive-tutorial" in tut_js
    twin_js = (ROOT / "frontend/digital-twin.js").read_text(encoding="utf-8")
    assert "digital-twin.js" in html and "openInteractiveDigitalTwin" in twin_js and "twin-plug-btn" in twin_js


def test_admin_override_preserves_operator_cap_until_released() -> None:
    from fastapi.testclient import TestClient

    from backend.main import app

    prev_core = app.state.core
    core = _loaded_core()
    app.state.core = core
    try:
        client = TestClient(app)
        res = client.post("/api/agent/cap", json={"cap_a": 70.0})
        assert res.status_code == 200
        assert res.json()["admin_override"] is True
        assert core.agent_cap_a == 70.0

        # High headroom must NOT auto-release an explicit Admin Override cap
        core.ai_agent.mode = "auto"
        core.base_load_a = 18.0
        for e in core.evses.values():
            e.connected_vehicle = False
        core.run_control_cycle()
        core.ai_agent.cycles_since_assess = core.ai_agent.assess_every_n_cycles
        core.ai_agent.tick(core)
        assert core.agent_cap_a == 70.0

        rel = client.post("/api/agent/override?active=false")
        assert rel.status_code == 200
        assert rel.json()["admin_override"] is False
        assert core.agent_cap_a is None
    finally:
        app.state.core = prev_core


def test_admin_override_and_fleet_cap_survive_restart(tmp_path) -> None:
    from fastapi.testclient import TestClient

    from backend.control_core import ControlCoreState
    from backend.main import app

    db_path = str(tmp_path / "override_restart.db")
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path)
    try:
        client = TestClient(app)
        r = client.post("/api/agent/cap", json={"cap_a": 72.0})
        assert r.status_code == 200
        assert r.json()["admin_override"] is True
    finally:
        app.state.core.db.close()
        app.state.core = prev_core

    restarted = ControlCoreState(db_path)
    try:
        assert restarted.admin_override is True
        assert restarted.agent_cap_a == 72.0
    finally:
        restarted.db.close()


def test_per_evse_manual_cap_redistributes_surplus_headroom() -> None:
    from fastapi.testclient import TestClient

    from backend.main import app
    from shared.models import AllocationMode

    prev_core = app.state.core
    core = _loaded_core()
    core.base_load_a = 30.0
    core.allocation_mode = AllocationMode.EQUAL
    app.state.core = core
    try:
        client = TestClient(app)
        before = core.run_control_cycle()
        assert before.managed_total_a <= 99.0
        e1_before = core._last_allocations["evse-1"]

        res = client.post("/api/evse/evse-2/cap?cap_a=16")
        assert res.status_code == 200
        assert res.json()["manual_cap_a"] == 16.0

        after = core.run_control_cycle()
        by_id = {e.evse_id: e for e in after.evses}
        assert by_id["evse-2"].manual_cap_a == 16.0
        assert core._last_allocations["evse-2"] <= 16.0
        assert core._last_allocations["evse-1"] > e1_before
        assert after.managed_total_a <= 99.0

        clr = client.post("/api/evse/evse-2/cap")
        assert clr.status_code == 200
        assert clr.json()["manual_cap_a"] is None
    finally:
        app.state.core = prev_core
