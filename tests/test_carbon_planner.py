"""Tests for the carbon-aware objective in the predictive charging planner (Python + JS parity)."""

from __future__ import annotations

import json
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

from backend.smart_planner import build_plan, carbon_intensity_g

ROOT = Path(__file__).resolve().parent.parent
OBJECTIVES = ("cost", "carbon", "balanced")
FLEET = [
    dict(evse_id="evse-1", status="idle", soc_pct=30, target_soc_pct=80, departure_minutes=840, priority=1, phases=3, connected_vehicle=True),
    dict(evse_id="evse-2", status="idle", soc_pct=45, target_soc_pct=80, departure_minutes=600, priority=1, phases=3, connected_vehicle=True),
    dict(evse_id="evse-3", status="idle", soc_pct=25, target_soc_pct=70, departure_minutes=300, priority=2, phases=1, connected_vehicle=True),
]


def test_carbon_intensity_profile_is_plausible_and_deterministic() -> None:
    values = [carbon_intensity_g(h) for h in range(24)]
    assert all(300.0 <= v <= 550.0 for v in values)
    assert carbon_intensity_g(0.0) == carbon_intensity_g(24.0) == 470.0
    assert carbon_intensity_g(6.0) == 520.0
    assert carbon_intensity_g(14.0) == 330.0
    assert carbon_intensity_g(14.0) < carbon_intensity_g(8.0) < carbon_intensity_g(20.0)
    assert 330.0 <= carbon_intensity_g(13.5) <= 360.0


def test_plan_reports_carbon_fields_and_respects_safety_for_all_objectives() -> None:
    plans = {obj: build_plan(FLEET, now_hour=17.0, current_gross_a=65.0, objective=obj) for obj in OBJECTIVES}
    for obj, plan in plans.items():
        assert plan["objective"] == obj and plan["summary"]["objective"] == obj
        for slot in plan["slots"]:
            assert 300.0 <= slot["carbon_g_per_kwh"] <= 550.0
            assert slot["planned_total_a"] <= slot["limit_for_ev_a"] + 0.01
            assert slot["planned_total_a"] + slot["net_base_a"] <= 99.0 + 0.01
        for arr in plan["series_a"].values():
            assert all(a == 0.0 or 6.0 <= a <= 32.0 for a in arr)
        for ev in plan["evses"]:
            assert {"planned_co2_g", "asap_co2_g", "co2_saved_g"}.issubset(ev)
            assert ev["planned_co2_g"] >= 0.0 and ev["asap_co2_g"] >= 0.0
        summary = plan["summary"]
        assert {"planned_co2_kg", "asap_co2_kg", "co2_saved_kg", "co2_saved_pct", "carbon_intensity_g_per_kwh"}.issubset(summary)
        assert summary["planned_co2_kg"] >= 0.0 and summary["co2_saved_pct"] <= 100.0

    # The carbon objective must never emit more CO2 than the cost objective, and cost must not be cheaper
    # than the carbon schedule (each objective optimises its own axis).
    cost, carbon, balanced = plans["cost"], plans["carbon"], plans["balanced"]
    assert carbon["summary"]["planned_co2_kg"] <= cost["summary"]["planned_co2_kg"] + 1e-6
    assert carbon["summary"]["co2_saved_kg"] > 0.0
    assert cost["summary"]["planned_cost_tl"] <= carbon["summary"]["planned_cost_tl"] + 1e-6
    assert balanced["summary"]["planned_cost_tl"] >= cost["summary"]["planned_cost_tl"] - 1e-6
    assert balanced["summary"]["planned_co2_kg"] >= carbon["summary"]["planned_co2_kg"] - 1e-6


def test_unknown_objective_falls_back_to_cost_and_is_unchanged() -> None:
    default = build_plan(FLEET, now_hour=17.0, current_gross_a=65.0)
    fallback = build_plan(FLEET, now_hour=17.0, current_gross_a=65.0, objective="nonsense")
    assert fallback["objective"] == "cost"
    assert fallback["summary"] == default["summary"]
    assert fallback["series_a"] == default["series_a"]


def test_ai_plan_endpoint_accepts_objective_and_validates_it() -> None:
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    for obj in OBJECTIVES:
        res = client.get("/api/ai/plan", params={"hour": 17, "objective": obj})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["objective"] == obj and body["summary"]["objective"] == obj
        assert "carbon_g_per_kwh" in body["slots"][0]
    assert client.get("/api/ai/plan", params={"hour": 17, "objective": "nuclear"}).status_code == 422
    fc = client.get("/api/ai/forecast", params={"hour": 12}).json()
    assert "carbon_g_per_kwh" in fc["slots"][0]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_python_and_javascript_planners_match_for_all_objectives() -> None:
    for objective in OBJECTIVES:
        script = textwrap.dedent(
            f"""
            global.window = {{}};
            require('{ROOT / "frontend" / "ai-model.js"}');
            require('{ROOT / "frontend" / "ai-planner.js"}');
            const evses = {json.dumps(FLEET)};
            const p = window.GridBalanceAI.buildPlan({{ evses, nowHour: 17.0, currentGrossA: 65.0, objective: "{objective}" }});
            console.log(JSON.stringify(p));
            """
        )
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        js = json.loads(out)
        py = build_plan(FLEET, now_hour=17.0, current_gross_a=65.0, objective=objective)
        assert js["objective"] == py["objective"]
        for key in (
            "planned_cost_tl",
            "asap_cost_tl",
            "savings_tl",
            "planned_co2_kg",
            "asap_co2_kg",
            "co2_saved_kg",
            "co2_saved_pct",
            "peak_planned_total_a",
        ):
            assert abs(js["summary"][key] - py["summary"][key]) < 0.05, (objective, key)
        for js_slot, py_slot in zip(js["slots"], py["slots"]):
            assert abs(js_slot["carbon_g_per_kwh"] - py_slot["carbon_g_per_kwh"]) < 0.2
            assert abs(js_slot["price_tl"] - py_slot["price_tl"]) < 1e-9
        for ev_id, arr in py["series_a"].items():
            assert all(abs(x - y) < 0.02 for x, y in zip(js["series_a"][ev_id], arr)), (objective, ev_id)


def test_carbon_objective_wiring_in_ui_and_static_demo() -> None:
    ai_view = (ROOT / "frontend" / "ai-view.js").read_text(encoding="utf-8")
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    planner_js = (ROOT / "frontend" / "ai-planner.js").read_text(encoding="utf-8")
    assert 'id="ai-objective"' in ai_view
    assert "objective=${encodeURIComponent(objective)}" in ai_view
    assert "carbon_g_kwh" in ai_view
    assert 'params.get("objective")' in demo and "objective: obj || \"cost\"" in demo
    assert "carbonIntensityG" in planner_js and "co2_saved_kg" in planner_js
