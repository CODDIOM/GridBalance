"""Natural-language operations copilot for the GridBalance AI Ops Agent.

The copilot is a *deterministic intent router*: it scores the operator's question against a
documented keyword model, keeps a short per-session memory so follow-up questions work, pulls the
authoritative numbers straight out of the control core, and answers with the exact evidence it
used. When ``GRIDBALANCE_LLM_BASE_URL`` is configured the deterministic answer is still returned
(so the UI never depends on the network), but an LLM-polished phrasing is added alongside it.

Chat can also *act*, but only when the caller passes ``allow_actions=True``: ``apply`` and
``dismiss`` then go through the same guardrailed executor as the insight cards, so the copilot can
never exceed the IEC 61851-1 ``6 A - 32 A`` / ``<= 99 A`` envelope.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from backend.agent_copilot_tr import detect_command, execute_command, is_turkish, localise_answer
from backend.agent_intent import Session, SessionStore, Turn, classify, normalise
from backend.agent_narration import grounded_qa, polish_answer
from backend.smart_planner import build_plan, current_hour, window_minutes
from backend.whatif_engine import simulate
from shared.config import GRID_CONFIG

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState

SESSIONS = SessionStore()

SUGGESTED_QUESTIONS = [
    "How much headroom do we have right now?",
    "Why is the agent recommending this?",
    "What is the cost so far today?",
    "What happens if I cap the feeder at 70 A?",
    "How is evse-2 doing?",
    "When is the next congestion risk?",
    "When should the EVs charge overnight?",
    "Are all chargers online?",
    "Show me the safety limits.",
    "Apply the top recommendation.",
]

def _top_insight(core: "ControlCoreState") -> Optional[dict[str, Any]]:
    insights = core.ai_agent.insights or []
    return insights[0] if insights else None


def _find_insight(core: "ControlCoreState", insight_id: Optional[str]) -> Optional[dict[str, Any]]:
    insights = core.ai_agent.insights or []
    if insight_id:
        match = next((i for i in insights if i["id"] == insight_id), None)
        if match is not None:
            return match
    return next((i for i in insights if i.get("action")), None)


def _answer_status(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    if core.agent_cap_a is not None:
        eff = round(min(eff, core.agent_cap_a), 1)
    v2g = sum(
        e.v2g_discharge_a
        for e in core.evses.values()
        if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"
    )
    net = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g)
    load = net + sum(e.current_a for e in core.evses.values())
    headroom = round(max(0.0, eff - core.safety_margin_a - load), 1)
    top = _top_insight(core)
    connected = sum(1 for e in core.evses.values() if e.connected_vehicle)
    verdict = f"Agent: {top['title']}." if top else "Agent has not assessed the feeder yet."
    missing = getattr(core.ai_agent, "near_misses", []) or []
    if missing:
        verdict += f" Closest inactive rule: {missing[0]['rule_id']} ({missing[0]['detail']})."
    text = (
        f"Feeder is drawing {load:.1f} A of a {eff:.1f} A envelope with {headroom:.1f} A headroom "
        f"({connected}/{GRID_CONFIG.evse_count} EVs connected, tariff {core._tou_tariff()[0]}). {verdict}"
    )
    facts = {
        "feeder_limit_a": eff,
        "managed_total_a": round(load, 1),
        "headroom_a": headroom,
        "connected_evses": connected,
        "agent_mode": core.ai_agent.mode,
        "agent_cap_a": core.agent_cap_a,
        "near_misses": missing[:3],
    }
    return text, facts, ["/api/agent/status", "/api/health"]


def _answer_explain(core: "ControlCoreState", insight_id: Optional[str] = None) -> tuple[str, dict[str, Any], list[str]]:
    top = _find_insight(core, insight_id) if insight_id else _top_insight(core)
    if not top:
        return (
            "The agent has not produced a recommendation yet — run `/api/agent/run` or wait for the next 2 s cycle.",
            {},
            ["/api/agent/run"],
        )
    evidence = ", ".join(f"{k}={v}" for k, v in list((top.get("evidence") or {}).items())[:4]) or "telemetry"
    memory = top.get("memory") or {}
    history = (
        f" It has succeeded {memory.get('samples', 0)} time(s) with a "
        f"{round((memory.get('success_rate') or 0) * 100)}% measured success rate."
        if memory.get("samples")
        else " It has no outcome history yet, so confidence is the static rule prior."
    )
    text = (
        f"{top['title']} — {top['rationale']} Evidence: {evidence}. "
        f"Confidence {round(top['confidence'] * 100)}% (static {round(top.get('base_confidence', top['confidence']) * 100)}%)."
        f"{history}"
    )
    if top.get("action"):
        text += f" Proposed action: {top['action']['label']}."
    return text, {
        "insight_id": top["id"],
        "has_action": bool(top.get("action")),
        "confidence": top["confidence"],
        "evidence": top.get("evidence", {}),
    }, [
        "/api/agent/status",
        f"/api/agent/apply:{top['id']}",
    ]


def _answer_cost(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    tier, rate = core._tou_tariff()
    text = (
        f"EPDK tariff tier is '{tier}' at {rate:.2f} TL/kWh. The site has delivered "
        f"{core.total_energy_kwh:.2f} kWh and avoided {core.estimated_cost_saved_tl:.2f} TL of peak energy so far "
        f"(≈ {core.estimated_cost_saved_tl * 30:.0f} TL projected/month)."
    )
    return text, {
        "tariff_tier": tier,
        "tariff_rate_per_kwh": rate,
        "total_energy_kwh": round(core.total_energy_kwh, 3),
        "estimated_cost_saved_tl": round(core.estimated_cost_saved_tl, 2),
    }, ["/api/billing", "/metrics"]


def _answer_safety(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    limit = core.feeder_limit_a
    hard_cap = min(99.0, limit)
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    text = (
        f"Hard envelope: {limit:.1f} A breaker, the agent may never exceed {hard_cap:.1f} A, "
        f"and thermal/sag derating currently allows {eff:.1f} A. Every EVSE is clamped to IEC 61851-1 "
        f"{GRID_CONFIG.evse_min_current_a:.0f}–{GRID_CONFIG.evse_max_current_a:.0f} A. "
        f"Live diagnostic: transformer {core.transformer_temp_c:.1f} °C, voltage {core.voltage_v:.1f} V, "
        f"safety margin {core.safety_margin_a:.1f} A."
    )
    return text, {
        "feeder_limit_a": limit,
        "agent_hard_cap_a": hard_cap,
        "effective_limit_a": eff,
        "evse_bounds_a": [GRID_CONFIG.evse_min_current_a, GRID_CONFIG.evse_max_current_a],
        "transformer_temp_c": round(core.transformer_temp_c, 1),
        "voltage_v": round(core.voltage_v, 1),
    }, ["/api/agent/status", "/api/config"]


def _answer_forecast(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    forecast = core.get_forecast()
    text = (
        f"Five-minute forecaster projects {forecast.get('predicted_base_5m_a', 0):.1f} A of base load "
        f"with '{forecast.get('congestion_risk', 'low')}' congestion risk "
        f"(trend {forecast.get('trend', 'stable')})."
    )
    if forecast.get("congestion_risk") == "high":
        text += " The agent will reserve a fleet cap before the surge lands."
    return text, forecast, ["/api/agent/status", "/api/system/kpis"]


def _answer_plan(core: "ControlCoreState", window: Optional[str] = None) -> tuple[str, dict[str, Any], list[str]]:
    hour = current_hour(core)
    evses = [e.model_dump(mode="json") for e in core.evses.values()]
    override = window_minutes(window, hour)
    if override is not None:
        evses = [{**e, "departure_minutes": override} for e in evses]
    limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    plan = build_plan(
        evses=evses,
        now_hour=hour,
        current_gross_a=core.base_load_a,
        feeder_limit_a=limit,
        margin_a=core.safety_margin_a,
        tariffs=core.tariff_rates,
        spot_price=core.spot_price_override_tl,
        voltage_v=core.voltage_v,
    )
    summary = plan.get("summary", {}) if isinstance(plan, dict) else {}
    facts = {
        "summary": summary,
        "now_hour": plan.get("now_hour") if isinstance(plan, dict) else None,
        "window": window or "asis",
        "limit_a": round(limit, 1),
        "evses": plan.get("evses", []) if isinstance(plan, dict) else [],
    }
    if not summary.get("evs_planned"):
        return (
            "No connected vehicle needs more energy right now, so there is nothing to schedule. "
            "Plug a vehicle in and I will spread its charging over the cheapest EPDK windows.",
            facts,
            ["/api/ai/plan", "/api/agent/status"],
        )
    text = (
        f"Cost-aware plan: {summary['evs_planned']} vehicle(s), {summary['planned_cost_tl']:.2f} TL planned "
        f"against {summary['asap_cost_tl']:.2f} TL if they charge immediately "
        f"({summary['savings_pct']:.1f}% saving, planned peak {summary['peak_planned_total_a']:.1f} A). "
    )
    if summary["all_feasible"]:
        text += "Every vehicle reaches its target SoC before departure inside the forecast headroom."
    else:
        text += (
            "Some vehicles cannot reach target SoC before departure at the current headroom; "
            "SoC-Priority serves the earliest departures first."
        )
    return text, facts, ["/api/ai/plan", "/api/agent/status", "/api/system/kpis"]


def _answer_evse(core: "ControlCoreState", evse_id: str) -> tuple[str, dict[str, Any], list[str]]:
    evse = core.evses.get(evse_id)
    if evse is None:
        return (
            f"I could not find '{evse_id}'. Known chargers: {', '.join(sorted(core.evses))}.",
            {},
            ["/api/summary"],
        )
    text = (
        f"{evse_id}: status {evse.status.value}, {evse.soc_pct:.0f}% SoC (target {evse.target_soc_pct:.0f}%), "
        f"limit {evse.allocated_limit_a:.1f} A, drawing {evse.current_a:.1f} A at {evse.power_kw:.1f} kW, "
        f"{evse.phases}-phase on {evse.assigned_phase}."
    )
    if evse.status.value == "offline":
        text += " It is currently OFFLINE — a soft OCPP reset is the safe recovery step."
    return text, evse.model_dump(), ["/api/summary", "/api/agent/status"]


def _answer_bess(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    v2g = sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline")
    net = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g)
    text = (
        f"BESS is at {core.bess_soc_pct:.0f}% SoC, discharging {core.bess_discharge_a:.1f} A "
        f"(Auto-BESS {'on' if core.auto_bess_enabled else 'off'}). Solar PV is contributing "
        f"{core.solar_generation_a:.1f} A and net base load is "
        f"{net:.1f} A."
    )
    if core.bess_soc_pct <= 15.0:
        text += " Discharge is blocked by the 15% SoC guardrail."
    return text, {
        "bess_soc_pct": round(core.bess_soc_pct, 1),
        "bess_discharge_a": round(core.bess_discharge_a, 1),
        "auto_bess_enabled": core.auto_bess_enabled,
        "solar_generation_a": round(core.solar_generation_a, 1),
    }, ["/api/bess", "/api/agent/status"]


def _answer_offline(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    offline = [e.evse_id for e in core.evses.values() if e.status.value == "offline"]
    if not offline:
        return "All chargers are online and heartbeating.", {"offline_evses": []}, ["/api/summary"]
    text = (
        f"Offline: {', '.join(offline)}. MQTT LWT releases their reservation in < 0.5 s and the 6 s "
        "watchdog flips them to OFFLINE; a soft OCPP reset is the recommended recovery."
    )
    return text, {"offline_evses": offline}, ["/api/summary", "/api/agent/status"]


def _answer_action(core: "ControlCoreState", cap: Optional[float]) -> tuple[str, dict[str, Any], list[str]]:
    if cap is None:
        return (
            "Tell me the amperage, e.g. 'cap the feeder at 70 A'. I will simulate it inside the "
            "IEC envelope first and only then propose the guardrailed action.",
            {},
            ["/api/agent/whatif"],
        )
    result = simulate(core, {"cap_a": cap})
    cap_a = result["scenario"]["cap_a"]
    verdict = result["verdict"]
    text = (
        f"Simulated a {cap_a:.1f} A fleet cap: feeder total {result['after']['total_a']:.1f} A, "
        f"headroom {result['after']['headroom_a']:.1f} A, verdict '{verdict}'. "
        f"Per-EVSE limits move by {sum(1 for e in result['per_evse'] if abs(e['delta_a']) >= 0.1)} charger(s)."
    )
    if not result["feasible"]:
        text += " That exceeds the envelope, so the guardrail would reject it."
    else:
        text += " Say 'apply' to enforce it, or POST /api/agent/cap."
    return text, {"simulation": result}, ["/api/agent/whatif", "/api/agent/cap"]


def _answer_apply(
    core: "ControlCoreState",
    insight_id: Optional[str],
    allow_actions: bool,
    operator: str,
) -> tuple[str, dict[str, Any], list[str]]:
    insight = _find_insight(core, insight_id)
    if insight is None or not insight.get("action"):
        return (
            "There is no executable recommendation right now, so nothing can be applied. "
            "Run a reasoning cycle first and I will queue the safest action it proposes.",
            {"applied": False, "requires_confirmation": False},
            ["/api/agent/run", "/api/agent/status"],
        )
    action = insight["action"]
    facts: dict[str, Any] = {
        "insight_id": insight["id"],
        "action": action["label"],
        "action_kind": action["kind"],
        "confidence": insight["confidence"],
        "applied": False,
        "requires_confirmation": not allow_actions,
    }
    if not allow_actions:
        return (
            f"Ready to apply '{action['label']}' for insight {insight['id']} "
            f"(confidence {round(insight['confidence'] * 100)}%). Chat cannot change the grid on its own: "
            "send the question again with `allow_actions=true` or press Apply on the insight card.",
            facts,
            [f"/api/agent/apply:{insight['id']}", "/api/agent/ask"],
        )
    result = core.ai_agent.apply(core, insight["id"], operator=operator)
    if not result.get("applied"):
        facts["reason"] = result.get("reason")
        return (
            f"The guardrail rejected '{action['label']}': {result.get('reason')}. "
            "Nothing changed on the feeder and the 6–32 A / 99 A bounds still hold.",
            facts,
            ["/api/agent/status"],
        )
    facts.update({"applied": True, "outcome": result.get("outcome"), "requires_confirmation": False})
    headroom = (result.get("outcome") or {}).get("headroom_after_a")
    text = f"Applied '{action['label']}' through the safety executor."
    try:
        if headroom is not None:
            text += f" Headroom is now {float(headroom):.1f} A."
    except (TypeError, ValueError):
        pass
    if (result.get("outcome") or {}).get("success") is False:
        text += " The measured outcome did not improve headroom, so the rule will lose confidence."
    return text, facts, ["/api/agent/status", "/api/agent/memory"]


def _answer_dismiss(
    core: "ControlCoreState",
    insight_id: Optional[str],
    allow_actions: bool,
    operator: str,
) -> tuple[str, dict[str, Any], list[str]]:
    insight = _find_insight(core, insight_id)
    if insight is None:
        return (
            "There is no active recommendation to dismiss.",
            {"dismissed": False},
            ["/api/agent/status"],
        )
    facts: dict[str, Any] = {
        "insight_id": insight["id"],
        "dismissed": False,
        "requires_confirmation": not allow_actions,
    }
    if not allow_actions:
        return (
            f"Dismissing {insight['id']} teaches me to trust that rule less. "
            "Send the question again with `allow_actions=true` to record the dismissal.",
            facts,
            ["/api/agent/ask", "/api/agent/memory"],
        )
    core.ai_agent.dismiss(core, insight["id"], operator=operator)
    facts["dismissed"] = True
    facts["requires_confirmation"] = False
    return (
        f"Recorded the dismissal of {insight['id']}. Its confidence now shrinks with every ignored "
        "recommendation, so a noisy rule fades out of the ranking.",
        facts,
        ["/api/agent/memory", "/api/agent/status"],
    )


def _answer_help() -> tuple[str, dict[str, Any], list[str]]:
    text = (
        "I can explain any recommendation, simulate or apply a fleet cap, report cost/safety/forecast "
        "state, inspect a single charger, plan overnight charging, and remember the last few turns so "
        "you can ask follow-ups. Try one of the suggested questions."
    )
    return text, {"intents": ["status", "explain", "cost", "safety", "forecast", "evse", "bess", "offline", "plan", "action", "apply", "dismiss", "help"]}, [
        "/api/agent/ask"
    ]


def _record_turn(
    session: Session,
    question: str,
    intent: str,
    entities: dict[str, Any],
    facts: dict[str, Any],
) -> None:
    session.record(
        Turn(
            question=question,
            intent=intent,
            entities=entities,
            insight_id=facts.get("insight_id"),
            cap_a=(facts.get("simulation") or {}).get("scenario", {}).get("cap_a"),
            evse_id=facts.get("evse_id"),
        )
    )


def answer(
    core: "ControlCoreState",
    question: str,
    session_id: str = "default",
    allow_actions: bool = False,
    operator: str = "copilot",
) -> dict[str, Any]:
    """Score the question, answer it deterministically, and remember the turn."""
    session = SESSIONS.get(session_id)
    context = session.context()
    decision = classify(question, context)
    intent = decision["intent"]
    entities = dict(decision["entities"])

    # Follow-ups inherit the subject of the previous turn.
    evse_id = entities.get("evse_id") or context.get("last_evse_id")
    cap = entities.get("amps")
    if cap is None and intent == "action" and context.get("last_cap_a") is not None:
        cap = context["last_cap_a"]
    insight_id = context.get("last_insight_id")

    tr = is_turkish(question)
    direct_cmd = detect_command(question)
    q_norm = normalise(question)
    plan_window = "overnight" if any(k in q_norm for k in ("overnight", "tonight", "gece")) else None

    if not q_norm:
        intent = "help"
        body, facts, sources = _answer_help()
    elif direct_cmd is not None:
        intent = "apply"
        body, facts, sources = execute_command(core, direct_cmd, allow_actions, operator, tr)
    elif intent == "apply":
        body, facts, sources = _answer_apply(core, insight_id, allow_actions, operator)
    elif intent == "dismiss":
        body, facts, sources = _answer_dismiss(core, insight_id, allow_actions, operator)
    elif intent == "evse":
        body, facts, sources = _answer_evse(core, evse_id or "")
    elif intent == "action":
        body, facts, sources = _answer_action(core, cap)
    elif intent == "explain":
        body, facts, sources = _answer_explain(core, insight_id)
    elif intent == "plan":
        body, facts, sources = _answer_plan(core, window=plan_window)
    elif intent == "cost":
        body, facts, sources = _answer_cost(core)
    elif intent == "forecast":
        body, facts, sources = _answer_forecast(core)
    elif intent == "offline":
        body, facts, sources = _answer_offline(core)
    elif intent == "bess":
        body, facts, sources = _answer_bess(core)
    elif intent == "safety":
        body, facts, sources = _answer_safety(core)
    elif intent == "help":
        body, facts, sources = _answer_help()
    else:
        body, facts, sources = _answer_status(core)

    if intent == "evse" and evse_id:
        facts = {**facts, "evse_id": evse_id}
    if tr and direct_cmd is None:
        body = localise_answer(intent, facts, body)
    _record_turn(session, question, intent, entities, facts)

    polished = None
    if intent == "status" and decision["scores"].get("status", 0.0) <= 0.0 and q_norm:
        polished = grounded_qa(question, body, facts)
    if polished is None:
        polished = polish_answer(question, body)
    return {
        "question": question,
        "intent": intent,
        "answer": body,
        "polished": polished,
        "facts": facts,
        "sources": sources,
        "confidence": decision["confidence"],
        "scores": decision["scores"],
        "entities": entities,
        "session": session.summary(),
        "requires_confirmation": bool(facts.get("requires_confirmation")),
        "suggestions": SUGGESTED_QUESTIONS,
        "llm": polished is not None,
    }
