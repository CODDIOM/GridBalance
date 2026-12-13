"""Phases 325-328 tests: what-if sandbox, outcome memory calibration, copilot, and parity."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from backend.agent_copilot import answer as copilot_answer
from backend.agent_memory import calibrate, summarise
from backend.ai_agent import AIOpsAgent
from backend.control_core import ControlCoreState
from backend.main import app
from backend.whatif_engine import simulate
from shared.config import APP_VERSION
from shared.models import EVSEStatus

ROOT = Path(__file__).resolve().parent.parent


def _core(base_load_a: float = 45.0, charging: int = 4) -> ControlCoreState:
    core = ControlCoreState(db_path=":memory:")
    core.base_load_a = base_load_a
    for i in range(1, 5):
        evse = core.evses[f"evse-{i}"]
        evse.connected_vehicle = i <= charging
        evse.status = EVSEStatus.CHARGING if i <= charging else EVSEStatus.IDLE
        evse.soc_pct = 35.0 + i * 10
    core.run_control_cycle()
    return core


def test_whatif_is_read_only_and_flags_infeasible_plans() -> None:
    core = _core(base_load_a=45.0)
    cap_before = core.agent_cap_a
    limits_before = {k: v.allocated_limit_a for k, v in core.evses.items()}
    phases_before = {k: v.assigned_phase for k, v in core.evses.items()}

    safe = simulate(core, {"cap_a": 80.0, "allocation_mode": "soc_priority"})
    assert safe["feasible"] is True
    assert safe["verdict"] in ("safe", "tight")
    assert safe["after"]["effective_limit_a"] == 80.0
    assert safe["after"]["total_a"] <= 80.0
    assert safe["scenario"]["cap_a"] == 80.0

    infeasible = simulate(core, {"cap_a": 20.0})
    assert infeasible["feasible"] is False
    assert infeasible["verdict"] == "violation"
    assert any("envelope" in note for note in infeasible["notes"])

    # Nothing in the live core may change.
    assert core.agent_cap_a == cap_before
    assert {k: v.allocated_limit_a for k, v in core.evses.items()} == limits_before
    assert {k: v.assigned_phase for k, v in core.evses.items()} == phases_before


def test_whatif_bess_headroom_and_phase_rebalance() -> None:
    core = _core(base_load_a=70.0)
    plan = simulate(core, {"bess_discharge_a": 15.0, "rebalance_phases": True})
    assert plan["after"]["bess_discharge_a"] == 15.0
    assert plan["after"]["net_base_a"] <= plan["before"]["net_base_a"]
    assert plan["after"]["phase_imbalance_a"] <= plan["before"]["phase_imbalance_a"]
    assert any("BESS" in note for note in plan["notes"])
    assert len(plan["per_evse"]) == 4
    assert all(6.0 <= e["after_a"] <= 32.0 for e in plan["per_evse"] if e["after_a"] > 0)


def test_outcome_memory_shrinks_confidence_toward_measured_success() -> None:
    no_history = calibrate("R4-congestion", 0.80, {})
    assert no_history["confidence"] == 0.80
    assert no_history["memory"]["samples"] == 0

    winning = calibrate("R4-congestion", 0.80, {"R4-congestion": {"samples": 4, "successes": 4}})
    assert winning["confidence"] == 0.90  # (4 + 4 * 0.8) / (4 + 4)

    losing = calibrate("R4-congestion", 0.80, {"R4-congestion": {"samples": 4, "successes": 0}})
    assert losing["confidence"] == 0.40  # (0 + 4 * 0.8) / (4 + 4)

    summary = summarise({"R4-congestion": {"samples": 4, "successes": 3}})
    assert summary["rules"][0]["success_rate"] == 0.75
    assert summary["total_outcomes"] == 4
    assert summary["overall_success_rate"] == 0.75


def test_apply_records_outcome_and_calibrates_next_assessment() -> None:
    core = _core(base_load_a=93.0)
    core.ai_agent.set_mode("auto")
    result = core.ai_agent.run_once(core)
    executed = result["executed"]
    assert executed is not None and executed["applied"] is True
    assert "outcome" in executed

    stats = core.db.agent_outcome_stats()
    assert stats, "applying an action must persist an outcome"
    rule_id = executed["insight_id"]
    assert stats[rule_id]["samples"] == 1

    core.ai_agent.run_once(core)
    calibrated = next(i for i in core.ai_agent.insights if i["id"] == rule_id)
    assert calibrated["memory"]["samples"] == 1
    assert calibrated["memory"]["success_rate"] in (0.0, 1.0)
    assert calibrated["base_confidence"] != calibrated["confidence"] or calibrated["memory"]["success_rate"] == 0.5

    status = core.ai_agent.status()
    assert status["memory"]["total_outcomes"] >= 1


def test_agent_whatif_memory_and_copilot_rest_surface() -> None:
    prev = app.state.core
    app.state.core = _core(base_load_a=93.0)
    try:
        client = TestClient(app)

        whatif = client.post(
            "/api/agent/whatif",
            json={"cap_a": 70.0, "bess_discharge_a": 10.0, "allocation_mode": "soc_priority"},
        )
        assert whatif.status_code == 200
        body = whatif.json()
        assert body["after"]["effective_limit_a"] == 70.0
        assert body["after"]["bess_discharge_a"] == 10.0
        assert body["scenario"]["allocation_mode"] == "soc_priority"
        assert "delta" in body and "per_evse" in body

        client.post("/api/agent/run")
        top = client.get("/api/agent/status").json()["insights"][0]
        applied = client.post("/api/agent/apply", json={"insight_id": top["id"]})
        assert applied.status_code == 200

        memory = client.get("/api/agent/memory").json()
        assert memory["total_outcomes"] >= 1
        assert memory["rules"][0]["samples"] >= 1
        assert memory["recent"][0]["insight_id"] == top["id"]
        assert client.delete("/api/agent/memory").json()["cleared"] is True
        assert client.get("/api/agent/memory").json()["total_outcomes"] == 0

        explanations = {
            "why is this recommended": "explain",
            "what is the cost so far": "cost",
            "cap the feeder at 70 A": "action",
            "how is evse-2 doing": "evse",
            "are all chargers online": "offline",
            "show me the safety limits": "safety",
        }
        for question, intent in explanations.items():
            payload = client.post("/api/agent/ask", json={"question": question}).json()
            assert payload["intent"] == intent, (question, payload["intent"])
            assert payload["answer"]
            assert payload["suggestions"]

        action = client.post("/api/agent/ask", json={"question": "cap the feeder at 70 A"}).json()
        assert action["facts"]["simulation"]["scenario"]["cap_a"] == 70.0

        catalog = client.get("/api/system/endpoints").json()
        for endpoint in ("/api/agent/whatif", "/api/agent/ask", "/api/agent/memory"):
            assert endpoint in catalog["endpoints"]
        assert catalog["version"] == APP_VERSION
    finally:
        app.state.core = prev


def test_copilot_routes_turkish_operator_questions() -> None:
    core = _core(base_load_a=45.0)
    cases = {
        "neden bu öneriliyor?": "explain",
        "maliyet ne kadar?": "cost",
        "evse-2 nasıl çalışıyor?": "evse",
        "tüm şarj cihazları çevrimiçi mi?": "offline",
        "güvenlik limitleri nedir?": "safety",
        "beslemeyi 70 A ile sınırla": "action",
    }
    for question, expected in cases.items():
        payload = copilot_answer(core, question)
        assert payload["intent"] == expected, (question, payload["intent"])
        assert payload["answer"]
        assert payload["suggestions"]
    action = copilot_answer(core, "beslemeyi 70 A ile sınırla")
    assert action["facts"]["simulation"]["scenario"]["cap_a"] == 70.0


def test_agent_lab_ui_parity_and_js_syntax() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    lab_js = (ROOT / "frontend" / "agent-lab.js").read_text(encoding="utf-8")
    rules_js = (ROOT / "frontend" / "agent-rules.js").read_text(encoding="utf-8")
    copilot_js = (ROOT / "frontend" / "agent-copilot.js").read_text(encoding="utf-8")
    demo_js = (ROOT / "frontend" / "agent-demo.js").read_text(encoding="utf-8")
    demo_sim = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")

    for element in ("agent-whatif-cap", "agent-whatif-bess", "agent-whatif-result", "agent-copilot-input"):
        assert f'id="{element}"' in html
    assert "agent-lab.js" in html and "agent-copilot.js" in html and f"?v={APP_VERSION}" in html

    for fn in (
        "runAgentWhatIf",
        "applyWhatIfCap",
        "askAgentCopilot",
        "refreshAgentMemory",
        "syncAgentLabLabels",
        "clearAgentMemory",
    ):
        assert fn in lab_js
    assert 'id="btn-agent-memory-clear"' in html
    assert "agent_memory_recent" in i18n and "agent_memory_clear" in i18n
    assert "agent_whatif_apply" in i18n
    assert ".agent-memory-recent" in css and ".agent-whatif-apply" in css
    assert "simulatePlan" in rules_js and "allocate(" in rules_js
    assert "GridBalanceAgentCopilot" in copilot_js and "explain" in copilot_js
    for route in ("/api/agent/whatif", "/api/agent/ask", "/api/agent/memory"):
        assert route in demo_js
    assert "calibrate" in demo_js and "GridBalanceAgentDemo.calibrate" in demo_sim
    assert "agent_whatif_title" in i18n and "agent_ask_btn" in i18n
    assert ".agent-lab" in css and ".agent-memory-row" in css

    node = shutil.which("node")
    if node:
        for rel in (
            "frontend/agent.js",
            "frontend/agent-lab.js",
            "frontend/agent-rules.js",
            "frontend/agent-copilot.js",
            "frontend/agent-demo.js",
            "frontend/demo-sim.js",
        ):
            subprocess.run([node, "--check", str(ROOT / rel)], check=True)


def test_agent_instances_do_not_share_state() -> None:
    first, second = AIOpsAgent(), AIOpsAgent()
    first.set_mode("auto")
    first.apply_count += 3
    assert second.mode == "shadow"
    assert second.apply_count == 0
