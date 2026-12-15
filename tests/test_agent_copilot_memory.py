"""Tests for the upgraded AI Ops Agent: copilot memory, guardrailed chat actions, multi-objective
learning, background narration, injectable thresholds, and the near-miss trace."""

from __future__ import annotations

import json
import time
import urllib.request

from backend.agent_copilot import SESSIONS
from backend.agent_copilot import answer as copilot_answer
from backend.agent_intent import classify
from backend.agent_memory import calibrate, quality_score
from backend.agent_narration import numbers_supported
from backend.agent_rules import THRESHOLDS, AgentThresholds, build_insights, collect_near_misses
from backend.control_core import ControlCoreState
from shared.models import EVSEStatus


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


def _ctx(**overrides: object) -> dict[str, object]:
    ctx: dict[str, object] = {
        "eff_limit_a": 99.0,
        "safety_margin_a": 1.0,
        "base_load_a": 30.0,
        "net_base_a": 30.0,
        "solar_a": 0.0,
        "bess_a": 0.0,
        "bess_soc_pct": 60.0,
        "temp_c": 40.0,
        "voltage_v": 400.0,
        "imbalance_a": 4.0,
        "tariff_tier": "off_peak",
        "tariff_rate": 2.0,
        "auto_bess": False,
        "auto_thermal": True,
        "fleet_cap_a": None,
        "headroom_a": 60.0,
        "forecast": {"predicted_base_5m_a": 32.0, "congestion_risk": "low"},
        "plan": {},
        "active_evses": ["evse-1"],
        "active_count": 1,
        "offline_evses": [],
        "allocation_mode": "equal",
    }
    ctx.update(overrides)
    return ctx


class _FakeResponse:
    def __init__(self, body: dict) -> None:
        self._body = body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self._body).encode("utf-8")


def test_follow_up_question_inherits_the_previous_charger() -> None:
    core = _core()
    first = copilot_answer(core, "how is evse-3 doing", session_id="follow-charger")
    assert first["intent"] == "evse"
    assert first["facts"]["evse_id"] == "evse-3"

    second = copilot_answer(core, "what about it?", session_id="follow-charger")
    assert second["intent"] == "evse"
    assert second["facts"]["evse_id"] == "evse-3"
    assert second["session"]["turns"] == 2
    assert second["session"]["last_intent"] == "evse"


def test_follow_up_amperage_builds_on_the_previous_simulation() -> None:
    core = _core()
    first = copilot_answer(core, "cap the feeder at 70 A", session_id="follow-amps")
    assert first["intent"] == "action"
    assert first["facts"]["simulation"]["scenario"]["cap_a"] == 70.0

    second = copilot_answer(core, "peki 60 A?", session_id="follow-amps")
    assert second["intent"] == "action"
    assert second["facts"]["simulation"]["scenario"]["cap_a"] == 60.0


def test_a_question_with_its_own_keywords_ignores_memory() -> None:
    session = SESSIONS.get("memory-gap")
    session.record(_turn("how is evse-2 doing", "evse"))
    assert classify("neden bu öneriliyor?", session.context())["intent"] == "explain"
    assert classify("are all chargers online", session.context())["intent"] == "offline"
    assert classify("peki?", session.context())["intent"] == "evse"


def _turn(question: str, intent: str):
    from backend.agent_intent import Turn

    return Turn(question=question, intent=intent, evse_id="evse-2")


def test_copilot_apply_needs_confirmation_then_runs_through_the_guardrails() -> None:
    core = _core(base_load_a=86.0)
    core.ai_agent.run_once(core)
    action_insight = next(i for i in core.ai_agent.insights if i["action"])
    cap_before = core.agent_cap_a

    preview = copilot_answer(core, "apply", session_id="apply-gate", allow_actions=False)
    assert preview["intent"] == "apply"
    assert preview["requires_confirmation"] is True
    assert preview["facts"]["applied"] is False
    assert core.agent_cap_a == cap_before, "chat must not mutate the feeder without opt-in"

    applied = copilot_answer(core, "apply it", session_id="apply-gate", allow_actions=True)
    assert applied["intent"] == "apply"
    assert applied["facts"]["applied"] is True
    assert applied["facts"]["insight_id"] == action_insight["id"]
    assert core.db.agent_outcome_stats(), "an applied action must teach the outcome memory"

    for evse in core.evses.values():
        assert 6.0 <= evse.allocated_limit_a <= 32.0
    assert core.agent_cap_a is None or core.agent_cap_a <= 99.0


def test_copilot_dismissal_is_recorded_and_shrinks_confidence() -> None:
    core = _core(base_load_a=86.0)
    core.ai_agent.run_once(core)
    top = next(i for i in core.ai_agent.insights if i["action"])

    preview = copilot_answer(core, "dismiss it", session_id="dismiss-gate")
    assert preview["intent"] == "dismiss"
    assert preview["facts"]["dismissed"] is False

    confirmed = copilot_answer(core, "dismiss it", session_id="dismiss-gate", allow_actions=True)
    assert confirmed["intent"] == "dismiss"
    assert confirmed["facts"]["dismissed"] is True

    stats = core.db.agent_outcome_stats()
    assert stats[top["id"]]["samples"] == 1
    assert stats[top["id"]]["successes"] == 0

    core.ai_agent.run_once(core)
    again = next(i for i in core.ai_agent.insights if i["id"] == top["id"])
    assert again["confidence"] < again["base_confidence"]


def test_quality_score_rewards_headroom_and_savings() -> None:
    assert quality_score(5.0, 0.0) == 0.5
    assert quality_score(-5.0, 0.0) == -0.5
    assert quality_score(0.0, -5.0) == 0.5
    assert quality_score(2.5, -2.5) == 0.5

    stats = {"R4-congestion": {"samples": 4, "successes": 4, "avg_headroom_gain_a": 5.0, "avg_cost_delta_tl": 0.0}}
    good = calibrate("R4-congestion", 0.85, stats)
    bad_stats = {"R4-congestion": {"samples": 4, "successes": 4, "avg_headroom_gain_a": -5.0, "avg_cost_delta_tl": 0.0}}
    bad = calibrate("R4-congestion", 0.85, bad_stats)
    assert good["confidence"] > bad["confidence"]
    assert good["memory"]["quality"] == 0.5
    assert bad["memory"]["quality"] == -0.5


def test_near_miss_trace_explains_rules_that_stayed_silent() -> None:
    ctx = _ctx(headroom_a=13.0, forecast={"predicted_base_5m_a": 31.0, "congestion_risk": "low"})
    insights = build_insights(ctx)
    assert not any(i["id"] == "R4-congestion" for i in insights)

    misses = collect_near_misses(ctx, insights)
    ids = {m["rule_id"] for m in misses}
    assert "R4-congestion" in ids
    r4 = next(m for m in misses if m["rule_id"] == "R4-congestion")
    assert r4["gap"] == 1.0
    assert "headroom_a=13.0" in r4["detail"]


def test_thresholds_are_injectable_without_editing_rule_bodies() -> None:
    ctx = _ctx(headroom_a=25.0)
    assert not any(i["id"] == "R4-congestion" for i in build_insights(ctx))

    tight = AgentThresholds(headroom_warn_a=30.0)
    assert any(i["id"] == "R4-congestion" for i in build_insights(ctx, tight))
    assert THRESHOLDS.headroom_warn_a == 12.0, "defaults must not drift"


def test_llm_narration_never_blocks_the_control_loop(monkeypatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_LLM_BASE_URL", "http://127.0.0.1:9")

    def slow_urlopen(*args: object, **kwargs: object) -> None:
        time.sleep(1.0)
        raise OSError("no endpoint")

    monkeypatch.setattr(urllib.request, "urlopen", slow_urlopen)
    core = _core(base_load_a=70.0)

    start = time.monotonic()
    core.ai_agent.assess(core)
    assert time.monotonic() - start < 0.5, "the reasoning pass must not wait for the LLM"
    assert core.ai_agent.narrative
    assert core.ai_agent.status()["narration"]["status"] in ("running", "idle", "unavailable")


def test_llm_narration_rejects_invented_numbers(monkeypatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_LLM_BASE_URL", "http://llm.invalid")

    def fake_urlopen(*args: object, **kwargs: object) -> _FakeResponse:
        return _FakeResponse({"choices": [{"message": {"content": "Feeder at 777.7 A is overloaded."}}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    core = _core(base_load_a=70.0)
    ctx = core.ai_agent._context(core)
    core.ai_agent.assess(core)

    worker = core.ai_agent.narration
    for _ in range(60):
        core.ai_agent._narration(ctx)
        if worker.status not in ("running", "disabled"):
            break
        time.sleep(0.05)

    assert worker.rejected == 1
    assert worker.text is None
    assert "777.7" not in core.ai_agent.narrative


def test_number_guard_reads_plain_text_but_ignores_identifiers() -> None:
    from backend.agent_narration import numbers_supported

    answer = "Feeder is drawing 74.0 A of a 95.0 A envelope with 18.5 A headroom (tariff peak)."
    assert numbers_supported(answer, answer, include_strings=True), "a rewrite may quote the answer's numbers"
    assert not numbers_supported("Feeder at 4.9 TL/kWh.", answer, include_strings=True)
    # Identifiers such as "evse-1" must not whitelist an invented figure for the narration guard.
    assert not numbers_supported("BESS at 80% SoC.", {"insights": [{"id": "R80-x"}]})


def test_dismiss_endpoint_and_copilot_ask_gate_over_rest() -> None:
    from fastapi.testclient import TestClient

    from backend.main import app

    prev = getattr(app.state, "core", None)
    core = _core(base_load_a=86.0)
    app.state.core = core
    try:
        client = TestClient(app)
        client.post("/api/agent/run")
        dismissed = client.post("/api/agent/dismiss", json={})
        assert dismissed.status_code == 200
        assert dismissed.json()["dismissed"] is True

        ask = client.post(
            "/api/agent/ask", json={"question": "apply", "session_id": "rest-gate", "allow_actions": False}
        ).json()
        assert ask["intent"] == "apply"
        assert ask["requires_confirmation"] is True
        assert ask["session"]["session_id"] == "rest-gate"

        catalog = client.get("/api/system/endpoints").json()
        assert "/api/agent/dismiss" in catalog["endpoints"]
    finally:
        app.state.core = prev


def test_agent_lab_wires_apply_and_dismiss_buttons() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    agent_js = (root / "frontend" / "agent.js").read_text(encoding="utf-8")
    lab_js = (root / "frontend" / "agent-lab.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "agent-demo.js").read_text(encoding="utf-8")
    copilot_js = (root / "frontend" / "agent-copilot.js").read_text(encoding="utf-8")
    i18n = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")
    css = (root / "frontend" / "styles.css").read_text(encoding="utf-8")

    # Insight cards carry both a bound action and a dismissal.
    assert "window.dismissAgentInsight = dismissAgentInsight" in agent_js
    assert "agent-insight-actions" in agent_js
    assert "/api/agent/dismiss" in agent_js

    # Copilot answers expose the same pair when they name an insight.
    assert "const insightId = (data.facts || {}).insight_id" in lab_js
    assert "agent-copilot-actions" in lab_js
    assert 'tOr("agent_apply_btn"' in lab_js and 'tOr("agent_dismiss_btn"' in lab_js

    # The static demo answers the dismissal endpoint and keeps a default chat session.
    assert 'url === "/api/agent/dismiss"' in demo_js
    assert "defaultSession" in copilot_js

    for key in ("agent_apply_btn", "agent_dismiss_btn", "agent_dismissed", "agent_dismiss_fail"):
        assert i18n.count(f"{key}:") == 2, f"{key} must exist in English and Turkish"
    assert "Uygula" in i18n and "Yok say" in i18n
    assert ".agent-copilot-actions" in css and ".agent-dismiss-btn" in css
    assert 'id="agent-copilot-answer"' in html and 'id="agent-insight-list"' in html


def test_agent_learning_and_near_misses_reach_prometheus() -> None:
    core = _core(base_load_a=86.0)
    core.ai_agent.run_once(core)
    actionable = next(i for i in core.ai_agent.insights if i["action"])
    core.ai_agent.dismiss(core, actionable["id"], operator="tester")
    core.ai_agent.run_once(core)

    text = core.format_prometheus_metrics()
    assert "gridbalance_agent_near_misses " in text
    assert "gridbalance_agent_outcomes_total 1" in text
    assert "gridbalance_agent_rule_quality_min " in text
    assert f'gridbalance_agent_rule_quality{{rule="{actionable["id"]}"}}' in text
    assert f'gridbalance_agent_rule_samples{{rule="{actionable["id"]}"}} 1' in text
    assert f'gridbalance_agent_rule_success_rate{{rule="{actionable["id"]}"}} 0.000' in text


def test_monitoring_assets_chart_agent_learning() -> None:
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parent.parent
    dashboard = json.loads((root / "infra" / "monitoring" / "grafana-dashboard.json").read_text(encoding="utf-8"))
    panels = dashboard["panels"]
    expressions = {target["expr"] for panel in panels for target in panel["targets"]}
    assert "gridbalance_agent_rule_quality" in expressions
    assert "gridbalance_agent_near_misses" in expressions
    assert len({panel["id"] for panel in panels}) == len(panels)

    alerts = yaml.safe_load((root / "infra" / "monitoring" / "alerts.yml").read_text(encoding="utf-8"))
    names = {rule["alert"] for group in alerts["groups"] for rule in group["rules"] if "alert" in rule}
    assert {"GridBalanceAgentRuleDegraded", "GridBalanceAgentNearMissCluster"} <= names


def test_number_guard_accepts_numbers_that_exist_in_the_context() -> None:
    ctx = {"base_load_a": 45.2, "voltage_v": 400.0, "nested": {"temp_c": 42.6}}
    assert numbers_supported("Base load is 45.2 A at 400.0 V and 42.6 °C.", ctx)
    assert not numbers_supported("Base load is 45.2 A at 999.0 V.", ctx)


def test_congestion_rule_offers_no_dead_cap_when_the_envelope_is_already_at_the_limit() -> None:
    """A cap at the live envelope changes nothing, so the insight must be advice only."""
    tight = _ctx(
        headroom_a=4.0,
        base_load_a=92.0,
        net_base_a=92.0,
        forecast={"predicted_base_5m_a": 92.0, "congestion_risk": "high"},
    )
    insight = next(i for i in build_insights(tight) if i["id"] == "R4-congestion")
    assert insight["action"] is None
    assert "shift flexible load" in insight["rationale"]

    roomy = _ctx(
        headroom_a=6.0,
        base_load_a=80.0,
        net_base_a=80.0,
        forecast={"predicted_base_5m_a": 80.0, "congestion_risk": "high"},
    )
    actionable = next(i for i in build_insights(roomy) if i["id"] == "R4-congestion")
    assert actionable["action"] is not None
    assert actionable["action"]["params"]["cap_a"] < 99.0


def test_outcome_quality_does_not_punish_a_tighter_envelope() -> None:
    """A fleet cap lowers the limit and the headroom by the same amount, so the score is neutral."""
    from backend.ai_agent import _outcome_quality

    before = {"headroom_a": 8.0, "effective_limit_a": 99.0, "cost_tl_per_hour": 10.0, "managed_total_a": 90.0}
    after = {"headroom_a": 2.0, "effective_limit_a": 93.0, "cost_tl_per_hour": 10.0, "managed_total_a": 90.0}
    assert _outcome_quality(before, after) == 0.0

    freed = {"headroom_a": 23.0, "effective_limit_a": 99.0, "cost_tl_per_hour": 6.0, "managed_total_a": 75.0}
    assert _outcome_quality(before, freed) > 0.0


def test_auto_mode_does_not_repeat_the_same_action_within_the_cooldown() -> None:
    """One pass every 10 s would otherwise re-apply the same cap and flood the outcome memory."""
    core = _core(base_load_a=92.0)
    core.ai_agent.set_mode("auto")
    for _ in range(12):
        core.ai_agent.run_once(core)

    stats = core.db.agent_outcome_stats()
    applied = sum(int(entry.get("samples", 0)) for entry in stats.values())
    assert applied <= 3, f"the cooldown must cap repeated work, saw {applied} outcomes"
    assert all(int(entry.get("samples", 0)) <= 1 for entry in stats.values()), stats
    core.db.close()


def test_autopilot_can_be_pinned_by_environment(monkeypatch) -> None:
    """A site restarts the core many times; Autopilot must survive a restart when configured."""
    from backend.ai_agent import AIOpsAgent

    monkeypatch.setenv("GRIDBALANCE_AGENT_MODE", "auto")
    assert AIOpsAgent().mode == "auto"

    monkeypatch.setenv("GRIDBALANCE_AGENT_MODE", "SHADOW")
    assert AIOpsAgent().mode == "shadow"

    monkeypatch.setenv("GRIDBALANCE_AGENT_MODE", "banana")
    assert AIOpsAgent().mode == "shadow", "an unknown value must fall back to the safe default"

    monkeypatch.delenv("GRIDBALANCE_AGENT_MODE")
    assert AIOpsAgent().mode == "shadow"


def test_autopilot_chosen_in_the_ui_survives_a_restart(tmp_path) -> None:
    """Pressing Autopilot must outlast a restart, not only the process memory."""
    from fastapi.testclient import TestClient

    from backend.control_core import ControlCoreState
    from backend.main import app

    db_path = str(tmp_path / "restart.db")
    prev_core = app.state.core
    app.state.core = ControlCoreState(db_path)
    try:
        client = TestClient(app)
        assert client.post("/api/agent/autonomy", json={"mode": "auto"}).status_code == 200
    finally:
        app.state.core.db.close()
        app.state.core = prev_core

    restarted = ControlCoreState(db_path)
    try:
        assert restarted.ai_agent.mode == "auto"
        assert restarted.db.get_agent_setting("mode") == "auto"
    finally:
        restarted.db.close()


def test_grounded_qa_answers_open_questions_and_rejects_fabricated_numbers(monkeypatch) -> None:
    from backend.agent_copilot import answer

    monkeypatch.setenv("GRIDBALANCE_LLM_BASE_URL", "http://llm.invalid")
    core = _core(base_load_a=45.0)
    core.ai_agent.assess(core)

    def fake_grounded(*args: object, **kwargs: object) -> _FakeResponse:
        return _FakeResponse({"choices": [{"message": {"content": "Feeder stays safely below 99 A with healthy margin."}}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_grounded)
    res_ok = answer(core, "What should the operator watch next?", session_id="qa-ok")
    assert res_ok["intent"] == "status"
    assert res_ok["polished"] == "Feeder stays safely below 99 A with healthy margin."

    def fake_fabricated(*args: object, **kwargs: object) -> _FakeResponse:
        return _FakeResponse({"choices": [{"message": {"content": "Feeder reached 777.7 A overload."}}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_fabricated)
    res_bad = answer(core, "What should the operator watch next?", session_id="qa-bad")
    assert res_bad["polished"] is None
    assert "777.7" not in (res_bad["answer"] or "")
