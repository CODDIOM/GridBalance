"""Tests for the ML base-load model, the predictive charging planner, and Python/JS parity."""

from __future__ import annotations

import json
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any

import pytest

from backend.ml_forecaster import forecast_curve, load_model, predict_gross_a, solar_a
from backend.smart_planner import MAX_A, MIN_A, N_SLOTS, build_plan, tariff_tier, window_minutes

ROOT = Path(__file__).resolve().parent.parent

FLEET = [
    dict(evse_id="evse-1", status="idle", soc_pct=32, target_soc_pct=80, departure_minutes=840, priority=1, phases=3, connected_vehicle=True),
    dict(evse_id="evse-2", status="idle", soc_pct=46, target_soc_pct=80, departure_minutes=600, priority=1, phases=3, connected_vehicle=True),
    dict(evse_id="evse-3", status="idle", soc_pct=20, target_soc_pct=90, departure_minutes=120, priority=2, phases=1, connected_vehicle=True),
    dict(evse_id="evse-4", status="idle", soc_pct=50, target_soc_pct=80, departure_minutes=120, priority=1, phases=3, connected_vehicle=False),
]


def test_model_card_and_honest_validation() -> None:
    m = load_model()
    assert m["model"] == "ridge_fourier_v1" and len(m["weights"]) == 1 + 2 * m["harmonics"]
    v = m["validation"]
    assert v["method"] == "leave-one-dataset-out"
    # The hybrid model must beat the persistence baseline overall on held-out datasets.
    assert v["mae_overall_a"]["hybrid"] < v["mae_overall_a"]["persistence"]
    assert len(m["solar_profile_a"]) == 24 and max(m["solar_profile_a"]) > 15.0
    assert solar_a(0.0) < 1.0 < solar_a(12.0)
    assert 10.0 < predict_gross_a(19.0) < 90.0


def test_forecast_curve_blends_live_offset_and_decays() -> None:
    now_gross = predict_gross_a(10.0) + 20.0
    curve = forecast_curve(10.0, now_gross)
    assert len(curve) == N_SLOTS
    assert abs(curve[0]["gross_a"] - now_gross) < 0.01
    far = curve[-1]
    assert abs(far["gross_a"] - predict_gross_a(far["hour"])) < 0.5


def test_plan_respects_safety_limits_and_saves_money() -> None:
    plan = build_plan(FLEET, now_hour=17.0, current_gross_a=65.0)
    assert plan["summary"]["evs_planned"] == 3  # unplugged EVSE-4 is excluded
    for slot in plan["slots"]:
        assert slot["planned_total_a"] <= slot["limit_for_ev_a"] + 0.01
        assert slot["planned_total_a"] + slot["net_base_a"] <= 99.0 + 0.01  # feeder cap (<= 99 A)
    for arr in plan["series_a"].values():
        assert all(a == 0.0 or MIN_A <= a <= MAX_A for a in arr)
    assert plan["summary"]["savings_tl"] > 0 and plan["summary"]["planned_cost_tl"] < plan["summary"]["asap_cost_tl"]
    by_id = {e["evse_id"]: e for e in plan["evses"]}
    assert by_id["evse-1"]["feasible"] and by_id["evse-1"]["final_soc_pct"] >= 79.9
    # 42 kWh in 2 h on a single-phase 230 V charger is physically impossible -> must be flagged, not hidden.
    assert by_id["evse-3"]["feasible"] is False and by_id["evse-3"]["shortfall_kwh"] > 0
    assert plan["summary"]["all_feasible"] is False


def test_plan_prefers_cheapest_tariff_slots() -> None:
    plan = build_plan([FLEET[0]], now_hour=17.0, current_gross_a=50.0)
    amps = plan["series_a"]["evse-1"]
    tiers = {s["slot"]: s["tier"] for s in plan["slots"]}
    charged = {tiers[i] for i, a in enumerate(amps) if a > 0}
    assert charged == {"off_peak"}  # 14 h window contains plenty of off-peak capacity
    assert tariff_tier(23.0) == "off_peak" and tariff_tier(18.0) == "peak" and tariff_tier(9.0) == "standard"


def test_spot_price_override_flattens_savings() -> None:
    plan = build_plan([FLEET[0]], now_hour=17.0, current_gross_a=50.0, spot_price=2.0)
    assert {s["tier"] for s in plan["slots"]} == {"spot"}
    assert plan["summary"]["savings_tl"] == 0.0


def test_ai_endpoints_and_ui_wiring() -> None:
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    card = client.get("/api/ai/model").json()
    assert card["model"] == "ridge_fourier_v1" and "weights" not in card
    fc = client.get("/api/ai/forecast", params={"hour": 8}).json()
    assert len(fc["slots"]) == N_SLOTS and fc["now_hour"] == 8.0
    plan = client.get("/api/ai/plan", params={"hour": 17}).json()
    assert plan["summary"]["peak_planned_total_a"] <= 99.0
    assert "/api/ai/plan" in client.get("/api/system/endpoints").json()["endpoints"]

    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    for needle in ("ai-model.js", "ai-planner.js", "ai-view.js"):
        assert needle in html
    assert '"/api/ai/plan"' in demo and "GridBalanceAI.buildPlan" in demo


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_python_and_javascript_planners_match() -> None:
    script = textwrap.dedent(
        f"""
        global.window = {{}};
        require('{ROOT / "frontend" / "ai-model.js"}');
        require('{ROOT / "frontend" / "ai-planner.js"}');
        const evses = {json.dumps(FLEET)};
        const p = window.GridBalanceAI.buildPlan({{ evses, nowHour: 17.0, currentGrossA: 65.0 }});
        console.log(JSON.stringify(p));
        """
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    js = json.loads(out)
    py = build_plan(FLEET, now_hour=17.0, current_gross_a=65.0)
    assert js["summary"]["evs_planned"] == py["summary"]["evs_planned"]
    for key in ("planned_cost_tl", "asap_cost_tl", "savings_tl", "peak_planned_total_a"):
        assert abs(js["summary"][key] - py["summary"][key]) < 0.05, key
    for a, b in zip(js["slots"], py["slots"]):
        assert abs(a["net_base_a"] - b["net_base_a"]) < 0.02 and abs(a["price_tl"] - b["price_tl"]) < 1e-9
    for ev_id, arr in py["series_a"].items():
        assert all(abs(x - y) < 0.02 for x, y in zip(js["series_a"][ev_id], arr)), ev_id


def test_whatif_parking_window_unlocks_offpeak_savings() -> None:
    assert window_minutes("asis", 11.0) is None and window_minutes("12", 11.0) == 720
    assert window_minutes("overnight", 11.0) == 20 * 60 and window_minutes("overnight", 6.9) == 60
    short = [{**e, "departure_minutes": 120} for e in FLEET[:2]]
    long = [{**e, "departure_minutes": window_minutes("overnight", 11.0)} for e in FLEET[:2]]
    assert build_plan(short, 11.0, 50.0)["summary"]["savings_tl"] == 0.0  # 2 h window: only standard tariff reachable
    assert build_plan(long, 11.0, 50.0)["summary"]["savings_tl"] > 0.0


def test_window_query_param_is_validated() -> None:
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    assert client.get("/api/ai/plan", params={"window": "overnight"}).status_code == 200
    assert client.get("/api/ai/plan", params={"window": "12"}).status_code == 200
    assert client.get("/api/ai/plan", params={"window": "../etc"}).status_code == 422


# --------------------------------------------------------------------------- agent / copilot wiring
def _loaded_core(base_load_a: float = 55.0, soc: float = 25.0, departure_minutes: int = 960):
    from backend.control_core import ControlCoreState
    from shared.models import EVSEStatus

    core = ControlCoreState(db_path=":memory:")
    core.base_load_a = base_load_a
    core.dataset_hour = "11:00"
    for i in range(1, 5):
        evse = core.evses[f"evse-{i}"]
        evse.connected_vehicle = True
        evse.status = EVSEStatus.CHARGING
        evse.soc_pct = soc + i * 4
        evse.target_soc_pct = 80.0
        evse.departure_minutes = departure_minutes
    return core


def test_agent_context_carries_the_predictive_schedule() -> None:
    from backend.ai_agent import AIOpsAgent

    agent = AIOpsAgent()
    ctx = agent._context(_loaded_core())
    plan = ctx["plan"]
    assert plan["evs_planned"] >= 1
    assert plan["limit_a"] > 0 and len(plan["infeasible"]) <= 4
    assert plan["peak_planned_total_a"] <= 99.0
    assert "shortfall_kwh" in plan and "peak_slot_hour" in plan


def test_plan_rule_flags_infeasible_schedule_and_savings() -> None:
    from backend.agent_rules import build_insights

    base: dict[str, Any] = {
        "eff_limit_a": 99.0,
        "safety_margin_a": 1.0,
        "base_load_a": 55.0,
        "net_base_a": 50.0,
        "solar_a": 5.0,
        "bess_a": 0.0,
        "bess_soc_pct": 80.0,
        "temp_c": 42.0,
        "voltage_v": 400.0,
        "imbalance_a": 2.0,
        "tariff_tier": "peak",
        "tariff_rate": 4.9,
        "auto_bess": True,
        "auto_thermal": True,
        "fleet_cap_a": None,
        "headroom_a": 48.0,
        "forecast": {"predicted_base_5m_a": 51.0, "congestion_risk": "low"},
        "active_evses": ["evse-1", "evse-2"],
        "active_count": 2,
        "offline_evses": [],
        "allocation_mode": "equal",
        "plan": {
            "all_feasible": False,
            "evs_planned": 2,
            "savings_tl": 12.5,
            "savings_pct": 22.0,
            "planned_cost_tl": 44.0,
            "asap_cost_tl": 56.5,
            "peak_planned_total_a": 62.0,
            "peak_slot_hour": 19.0,
            "limit_a": 99.0,
            "infeasible": ["evse-3"],
            "shortfall_kwh": 5.5,
        },
    }
    infeasible = {i["id"]: i for i in build_insights(base)}
    insight = infeasible["R11-plan-infeasible"]
    assert insight["severity"] == "warning" and insight["auto_ok"] is True
    assert insight["action"]["kind"] == "set_mode" and insight["action"]["params"]["mode"] == "soc_priority"
    assert insight["evidence"]["shortfall_kwh"] == 5.5

    feasible = {i["id"]: i for i in build_insights({**base, "plan": {**base["plan"], "all_feasible": True}})}
    assert "R11-plan-infeasible" not in feasible
    saving = feasible["R12-plan-savings"]
    assert saving["severity"] == "info" and saving["action"] is None
    assert saving["confidence"] >= 0.5

    # Off-peak already is the cheapest window, so there is nothing to shift.
    offpeak = {i["id"] for i in build_insights({**base, "tariff_tier": "off_peak", "plan": {**base["plan"], "all_feasible": True}})}
    assert "R12-plan-savings" not in offpeak


def test_copilot_answers_plan_questions_in_both_languages() -> None:
    from backend.agent_copilot import answer as copilot_answer

    core = _loaded_core()
    for question in ("When should the EVs charge overnight?", "gece boyu şarj planı nedir?"):
        payload = copilot_answer(core, question)
        assert payload["intent"] == "plan", question
        summary = payload["facts"]["summary"]
        assert summary["evs_planned"] >= 1
        assert "/api/ai/plan" in payload["sources"]
        assert "TL" in payload["answer"]


def test_static_demo_mirrors_the_plan_rule_and_copilot_intent() -> None:
    rules_js = (ROOT / "frontend" / "agent-rules.js").read_text(encoding="utf-8")
    copilot_js = (ROOT / "frontend" / "agent-copilot.js").read_text(encoding="utf-8")
    demo_sim = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    for needle in ("R11-plan-infeasible", "R12-plan-savings", "plan.savingsPct"):
        assert needle in rules_js, needle
    assert "PLAN" in copilot_js and "planAnswer" in copilot_js
    assert "plan: planCtx" in demo_sim
    script = textwrap.dedent(
        """
        const fs = require("fs");
        const vm = require("vm");
        const ctx = { window: {}, console, fetch: async () => ({ json: async () => ({}) }) };
        vm.createContext(ctx);
        vm.runInContext(fs.readFileSync("frontend/ai-model.js", "utf8"), ctx);
        vm.runInContext(fs.readFileSync("frontend/ai-planner.js", "utf8"), ctx);
        vm.runInContext(fs.readFileSync("frontend/agent-rules.js", "utf8"), ctx);
        const plan = ctx.window.GridBalanceAI.buildPlan({ evses: [], nowHour: 17, currentGrossA: 60, feederLimitA: 99 });
        const base = { netBase: 60, headroom: 30, effLimit: 99, tempC: 40, voltageV: 400, imbalanceA: 2,
          tariffTier: "peak", tariffRate: 4.9, bessA: 0, bessSoc: 80, solarA: 2, baseLoadA: 60, fleetCap: null,
          activeCount: 1, allocationMode: "equal", offline: [], bessEnabled: true, thermalEnabled: true,
          congestionRisk: "low", predictedBase5m: 61,
          plan: { allFeasible: false, evsPlanned: 1, savingsTl: 9, savingsPct: 18, plannedCostTl: 41,
            asapCostTl: 50, peakPlannedTotalA: 58, peakSlotHour: 19, infeasible: ["evse-2"], shortfallKwh: 3 } };
        const ids = ctx.window.GridBalanceAgentRules.computeAgentInsights(base).map((i) => i.id);
        console.log(JSON.stringify({ ids, planned: plan.summary.evs_planned }));
        """
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    payload = json.loads(out)
    assert "R11-plan-infeasible" in payload["ids"]
    assert payload["planned"] == 0


def test_committed_model_is_reproducible_from_the_training_script() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "train_baseload_model", ROOT / "scripts" / "train_baseload_model.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    generated = module.build_model()
    committed = json.loads((ROOT / "data" / "ml_baseload_model.json").read_text(encoding="utf-8"))
    assert generated == committed, "retrain with scripts/train_baseload_model.py and commit the artifact"
    assert len(generated["training"]["datasets_sha256"]) == 64

    ai_model_js = (ROOT / "frontend" / "ai-model.js").read_text(encoding="utf-8")
    assert "do not edit by hand" in ai_model_js
    assert json.dumps(committed) in ai_model_js


def test_apply_ai_plan_updates_schedules_ocpp_and_demo_parity() -> None:
    from fastapi.testclient import TestClient

    from backend.control_core import ControlCoreState
    from backend.main import app

    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        # Empty fleet (all IDLE / unplugged) -> applied=False cleanly
        empty_res = client.post("/api/ai/apply", params={"window": "overnight"}).json()
        assert empty_res["applied"] is False

        # Plug two EVs cleanly and apply overnight schedule
        app.state.core.evses["evse-1"].connected_vehicle = True
        app.state.core.evses["evse-1"].soc_pct = 30.0
        app.state.core.evses["evse-1"].target_soc_pct = 80.0
        app.state.core.evses["evse-2"].connected_vehicle = True
        app.state.core.evses["evse-2"].soc_pct = 55.0
        app.state.core.evses["evse-2"].target_soc_pct = 80.0

        res = client.post("/api/ai/apply", params={"window": "12", "hour": 17.0}).json()
        assert res["applied"] is True
        assert len(res["evses_updated"]) >= 2
        for item in res["evses_updated"]:
            assert item["departure_minutes"] == 720
            assert 6.0 <= item["slot0_cap_a"] <= 32.0
            assert 1 <= item["priority"] <= 3
        assert app.state.core.evses["evse-1"].departure_minutes == 720
        assert any(log["action"] == "SetChargingProfile" and log["payload"].get("source") == "ai-planner" for log in app.state.core.ocpp_log)
        assert "/api/ai/apply" in client.get("/api/system/endpoints").json()["endpoints"]
    finally:
        app.state.core.db.close()
        app.state.core = prev_core

    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    ai_view = (ROOT / "frontend" / "ai-view.js").read_text(encoding="utf-8")
    assert "/api/ai/apply" in demo and "applyDemoPlan" in demo
    assert "btn-ai-apply" in ai_view and "/api/ai/apply" in ai_view

    script = textwrap.dedent(
        f"""
        global.window = {{}};
        require('{ROOT / "frontend" / "ai-model.js"}');
        require('{ROOT / "frontend" / "ai-planner.js"}');
        require('{ROOT / "frontend" / "demo-state.js"}');
        const st = window.GridBalanceDemoHelpers.createDemoState();
        const plan = window.GridBalanceAI.buildPlan({{ evses: st.evses, nowHour: 17.0, currentGrossA: 65.0 }});
        const out = window.GridBalanceAI.applyDemoPlan(st, plan, (sev, src, msg) => st.alerts.unshift({{ severity: sev, source: src, message: msg }}));
        console.log(JSON.stringify({{ applied: out.applied, updated: out.evses_updated.length, ocppSource: st.ocppLog[0].payload.source }}));
        """
    )
    js_out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert js_out["applied"] is True and js_out["updated"] == 3 and js_out["ocppSource"] == "ai-planner"


def test_agent_autopilot_syncs_ai_schedule_in_backend_and_demo() -> None:
    from backend.control_core import ControlCoreState

    core = ControlCoreState(":memory:")
    try:
        core.base_load_a = 62.0  # Peak tariff tier (> 55 A), moderate headroom
        core.dataset_hour = "18:00"  # Deterministic evening window so 12h span reaches off-peak at any clock hour
        for i in range(1, 3):
            ev = core.evses[f"evse-{i}"]
            ev.connected_vehicle = True
            ev.soc_pct = 30.0
            ev.target_soc_pct = 80.0
            ev.departure_minutes = 720  # Overnight horizon boosts off-peak shift savings (>= 15%)
        core.auto_bess_enabled = True
        core.auto_thermal_enabled = True
        core.ai_agent.set_mode("auto")
        core.ai_agent.run_once(core)  # Ensure clean initial insights
        # Clear any non-plan auto action that may have run first, then trigger second cycle at peak
        core.allocation_mode = core.allocation_mode.__class__("soc_priority")
        core.ai_agent._auto_applied_at.pop("auto:ai_schedule", None)
        plan_res = core.ai_agent._auto_sync_schedule(core, 999999.0)
        assert plan_res is not None and plan_res["applied"] is True
        assert plan_res["insight_id"] == "R12-plan-savings"
        assert core.ai_agent._auto_sync_schedule(core, 1000010.0) is None  # Cooldown enforced
        assert any(o["action_kind"] == "apply_ai_schedule" for o in core.db.list_agent_outcomes(10))
    finally:
        core.db.close()

    script = textwrap.dedent(
        f"""
        global.window = {{}};
        require('{ROOT / "frontend" / "ai-model.js"}');
        require('{ROOT / "frontend" / "ai-planner.js"}');
        require('{ROOT / "frontend" / "demo-state.js"}');
        require('{ROOT / "frontend" / "agent-rules.js"}');
        require('{ROOT / "frontend" / "agent-demo.js"}');
        const st = window.GridBalanceDemoHelpers.createDemoState();
        st.tariffTier = 'peak';
        st.evses.forEach((e) => {{ if (e.connected_vehicle) e.departure_minutes = 720; }});
        const plan = window.GridBalanceAI.buildPlan({{ evses: st.evses, nowHour: 17.0, currentGrossA: 65.0 }});
        const r1 = window.GridBalanceAgentDemo.tickAuto(st, plan, {{}});
        const r2 = window.GridBalanceAgentDemo.tickAuto(st, plan, {{}});
        console.log(JSON.stringify({{ first: r1, second: r2, agentMode: st.agentMode, outcomes: st.agentOutcomes.length }}));
        """
    )
    js_out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert js_out["agentMode"] == "auto"
    assert js_out["first"]["applied"] is True and js_out["first"]["insight_id"] == "R12-plan-savings"
    assert js_out["second"] is None and js_out["outcomes"] >= 1


def test_copilot_overnight_window_turkish_and_commands() -> None:
    from backend.agent_copilot import answer as copilot_answer
    from backend.control_core import ControlCoreState
    from shared.models import EVSEStatus

    core = ControlCoreState(":memory:")
    try:
        core.base_load_a = 62.0
        for i in (1, 2):
            ev = core.evses[f"evse-{i}"]
            ev.connected_vehicle = True
            ev.status = EVSEStatus.CHARGING
            ev.soc_pct = 30.0
            ev.target_soc_pct = 80.0
            ev.departure_minutes = 120
        plan_res = copilot_answer(core, "gece boyu şarj planı nedir?")
        assert plan_res["intent"] == "plan"
        assert plan_res["facts"]["window"] == "overnight"
        assert "TL" in plan_res["answer"] and "tasarruf" in plan_res["answer"]

        # Direct commands enforce confirmation first, then execute safely
        preview = copilot_answer(core, "otopilotu aç", allow_actions=False)
        assert preview["requires_confirmation"] is True and core.ai_agent.mode == "shadow"
        executed = copilot_answer(core, "otopilotu aç", allow_actions=True)
        assert executed["facts"]["applied"] is True and core.ai_agent.mode == "auto"

        plan_exec = copilot_answer(core, "planı uygula", allow_actions=True)
        assert plan_exec["facts"]["applied"] is True
        assert plan_exec["facts"]["evses_updated"] >= 2
    finally:
        core.db.close()

    script = textwrap.dedent(
        f"""
        global.window = {{}};
        require('{ROOT / "frontend" / "ai-model.js"}');
        require('{ROOT / "frontend" / "ai-planner.js"}');
        require('{ROOT / "frontend" / "demo-state.js"}');
        require('{ROOT / "frontend" / "agent-rules.js"}');
        require('{ROOT / "frontend" / "agent-copilot.js"}');
        const st = window.GridBalanceDemoHelpers.createDemoState();
        const p = window.GridBalanceAgentCopilot.answer(st, 'gece boyu şarj planı nedir?');
        const c1 = window.GridBalanceAgentCopilot.answer(st, 'otopilotu kapat', null, {{ allowActions: false }});
        const c2 = window.GridBalanceAgentCopilot.answer(st, 'otopilotu kapat', null, {{ allowActions: true }});
        console.log(JSON.stringify({{ win: p.facts.window, ans: p.answer, c1Req: c1.requires_confirmation, modeAfter: st.agentMode, c2App: c2.facts.applied }}));
        """
    )
    js_out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert js_out["win"] == "overnight" and "TL" in js_out["ans"] and "tasarruf" in js_out["ans"]
    assert js_out["c1Req"] is True and js_out["c2App"] is True and js_out["modeAfter"] == "shadow"


def test_autonomous_v2g_peak_shave_and_release() -> None:
    from backend.agent_actions import apply_action
    from backend.agent_v2g import maybe_auto_v2g
    from backend.control_core import ControlCoreState
    from shared.models import EVSEStatus

    core = ControlCoreState(":memory:")
    try:
        core.base_load_a = 68.0
        ev1 = core.evses["evse-1"]
        ev1.connected_vehicle = True
        ev1.status = EVSEStatus.CHARGING
        ev1.soc_pct = 75.0
        ev1.departure_minutes = 300

        core.ai_agent.set_mode("auto")
        res = maybe_auto_v2g(core.ai_agent, core, 1000.0, 300.0)
        assert res is not None and res["insight_id"] == "R13-v2g-peak-shave"
        assert ev1.v2g_enabled is True and ev1.v2g_discharge_a == 10.0

        # Guardrail blocks V2G if EV SoC <= 25%
        ev2 = core.evses["evse-2"]
        ev2.soc_pct = 20.0
        ok, reason, _ = apply_action(core, {"kind": "set_v2g", "params": {"evse_id": "evse-2", "enabled": True, "amps": 10.0}})
        assert ok is False and "25%" in reason

        # Off-peak or low base load triggers automatic release so EV recharges before departure
        core.base_load_a = 25.0
        rel = maybe_auto_v2g(core.ai_agent, core, 1350.0, 300.0)
        assert rel is not None and rel["insight_id"] == "R13-v2g-release"
        assert ev1.v2g_enabled is False and ev1.v2g_discharge_a == 0.0
    finally:
        core.db.close()
