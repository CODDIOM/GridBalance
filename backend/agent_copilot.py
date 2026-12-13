"""Natural-language operations copilot for the GridBalance AI Ops Agent.

The copilot is a *deterministic intent router*: it pattern-matches the operator's question,
pulls the authoritative numbers straight out of the control core, and answers with the exact
evidence it used. When ``GRIDBALANCE_LLM_BASE_URL`` is configured the deterministic answer is
still returned (so the UI never depends on the network), but an LLM-polished phrasing is added
alongside it.
"""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING, Any, Optional

from backend.smart_planner import build_plan, current_hour
from backend.whatif_engine import simulate
from shared.config import GRID_CONFIG

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState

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
]

_ACTION_PATTERNS = ("cap", "limit", "throttle", "sınırla", "sinirla")
_COST_PATTERNS = ("cost", "tariff", "price", "saving", "kwh", "maliyet", "tarife", "tasarruf")
_TL_CURRENCY = re.compile(r"(?<!\w)tl(?!\w)")
_SAFETY_PATTERNS = ("safe", "safety", "breaker", "envelope", "margin", "limit", "güvenlik", "sigorta")
_FORECAST_PATTERNS = ("forecast", "predict", "next", "soon", "tahmin", "öngörü", "ongoru", "risk")
_PLAN_PATTERNS = (
    "plan",
    "schedule",
    "when should",
    "overnight",
    "tonight",
    "program",
    "zamanla",
    "planı",
    "plani",
    "gece boyu",
    "ne zaman şarj",
    "ne zaman sarj",
)
_BESS_PATTERNS = ("bess", "battery", "batarya", "storage", "solar", "güneş", "gunes")
_OFFLINE_PATTERNS = (
    "offline",
    "online",
    "lwt",
    "disconnected",
    "heartbeat",
    "kopuk",
    "çevrimdışı",
    "cevrimdisi",
    "çevrimiçi",
    "cevrimici",
)
_EXPLAIN_PATTERNS = ("why", "explain", "reason", "neden", "açıkla", "acikla", "gerekçe", "gerekce")
_HELP_PATTERNS = ("help", "what can you", "yardım", "yardim", "komut")


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _match(text: str, patterns: tuple[str, ...]) -> bool:
    return any(p in text for p in patterns)


def _mentions_cost(text: str) -> bool:
    """Turkish words like 'limitleri' contain 'tl', so match the currency by word."""
    return _match(text, _COST_PATTERNS) or _TL_CURRENCY.search(text) is not None


def _evse_id(text: str) -> Optional[str]:
    match = re.search(r"evse[\s-]?(\d+)", text)
    if match:
        return f"evse-{int(match.group(1))}"
    match = re.search(r"(?:charger|şarj|sarj)\s*#?\s*(\d+)", text)
    return f"evse-{int(match.group(1))}" if match else None


def _amps(text: str) -> Optional[float]:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:a\b|amp|amper)", text)
    return float(match.group(1)) if match else None


def _top_insight(core: "ControlCoreState") -> Optional[dict[str, Any]]:
    insights = core.ai_agent.insights or []
    return insights[0] if insights else None


def _answer_status(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    if core.agent_cap_a is not None:
        eff = round(min(eff, core.agent_cap_a), 1)
    net = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a)
    load = net + sum(e.current_a for e in core.evses.values())
    headroom = round(max(0.0, eff - core.safety_margin_a - load), 1)
    top = _top_insight(core)
    connected = sum(1 for e in core.evses.values() if e.connected_vehicle)
    verdict = f"Agent: {top['title']}." if top else "Agent has not assessed the feeder yet."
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
    }
    return text, facts, ["/api/agent/status", "/api/health"]


def _answer_explain(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    top = _top_insight(core)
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
    return text, {"insight_id": top["id"], "confidence": top["confidence"], "evidence": top.get("evidence", {})}, [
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
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    text = (
        f"Hard envelope: {GRID_CONFIG.feeder_limit_a:.0f} A breaker, the agent may never exceed 99 A, "
        f"and thermal/sag derating currently allows {eff:.1f} A. Every EVSE is clamped to IEC 61851-1 "
        f"{GRID_CONFIG.evse_min_current_a:.0f}–{GRID_CONFIG.evse_max_current_a:.0f} A. "
        f"Live diagnostic: transformer {core.transformer_temp_c:.1f} °C, voltage {core.voltage_v:.1f} V, "
        f"safety margin {core.safety_margin_a:.1f} A."
    )
    return text, {
        "feeder_limit_a": GRID_CONFIG.feeder_limit_a,
        "agent_hard_cap_a": 99.0,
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


def _answer_plan(core: "ControlCoreState") -> tuple[str, dict[str, Any], list[str]]:
    hour = current_hour(core)
    limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    plan = build_plan(
        evses=[e.model_dump(mode="json") for e in core.evses.values()],
        now_hour=hour,
        current_gross_a=core.base_load_a,
        feeder_limit_a=limit,
        margin_a=core.safety_margin_a,
        tariffs=core.tariff_rates,
        spot_price=core.spot_price_override_tl,
        voltage_v=core.voltage_v,
    )
    summary = plan["summary"]
    facts = {
        "summary": summary,
        "now_hour": plan["now_hour"],
        "limit_a": round(limit, 1),
        "evses": plan["evses"],
    }
    if not summary["evs_planned"]:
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
    text = (
        f"BESS is at {core.bess_soc_pct:.0f}% SoC, discharging {core.bess_discharge_a:.1f} A "
        f"(Auto-BESS {'on' if core.auto_bess_enabled else 'off'}). Solar PV is contributing "
        f"{core.solar_generation_a:.1f} A and net base load is "
        f"{max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a):.1f} A."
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


def _answer_action(core: "ControlCoreState", text_in: str) -> tuple[str, dict[str, Any], list[str]]:
    cap = _amps(text_in)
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
        text += " Say 'apply' on the insight card, or POST /api/agent/cap to enforce it."
    return text, {"simulation": result}, ["/api/agent/whatif", "/api/agent/cap"]


def _answer_help() -> tuple[str, dict[str, Any], list[str]]:
    text = "I can explain any recommendation, simulate a fleet cap, report cost/safety/forecast state, and inspect a single charger. Try one of the suggested questions."
    return text, {"intents": ["status", "explain", "cost", "safety", "forecast", "evse", "bess", "offline", "action"]}, [
        "/api/agent/ask"
    ]


def _llm_polish(question: str, answer: str) -> Optional[str]:
    base_url = os.getenv("GRIDBALANCE_LLM_BASE_URL")
    if not base_url:
        return None
    import json
    import urllib.request

    payload = {
        "model": os.getenv("GRIDBALANCE_LLM_MODEL", "gpt-4o-mini"),
        "messages": [
            {"role": "system", "content": "Rewrite the operator answer in one clear sentence. Keep every number."},
            {"role": "user", "content": json.dumps({"question": question, "answer": answer})},
        ],
        "temperature": 0.1,
        "max_tokens": 120,
    }
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.getenv('GRIDBALANCE_LLM_API_KEY', 'local')}",
        },
        method="POST",
    )
    try:  # pragma: no cover - network path
        with urllib.request.urlopen(request, timeout=2.5) as response:
            body = json.loads(response.read().decode("utf-8"))
        return str(body["choices"][0]["message"]["content"]).strip()
    except Exception:  # noqa: BLE001
        return None


def answer(core: "ControlCoreState", question: str) -> dict[str, Any]:
    """Route a natural-language question to the right deterministic handler."""
    text = _normalise(question)
    if not text:
        body, facts, sources = _answer_help()
        intent, confidence = "help", 0.9
    elif _evse_id(text) and not _match(text, _ACTION_PATTERNS):
        intent, confidence = "evse", 0.92
        body, facts, sources = _answer_evse(core, _evse_id(text) or "")
    elif _match(text, _ACTION_PATTERNS) and _amps(text) is not None:
        intent, confidence = "action", 0.9
        body, facts, sources = _answer_action(core, text)
    elif _match(text, _EXPLAIN_PATTERNS):
        intent, confidence = "explain", 0.93
        body, facts, sources = _answer_explain(core)
    elif _match(text, _PLAN_PATTERNS):
        intent, confidence = "plan", 0.89
        body, facts, sources = _answer_plan(core)
    elif _mentions_cost(text):
        intent, confidence = "cost", 0.9
        body, facts, sources = _answer_cost(core)
    elif _match(text, _FORECAST_PATTERNS):
        intent, confidence = "forecast", 0.88
        body, facts, sources = _answer_forecast(core)
    elif _match(text, _OFFLINE_PATTERNS):
        intent, confidence = "offline", 0.9
        body, facts, sources = _answer_offline(core)
    elif _match(text, _BESS_PATTERNS):
        intent, confidence = "bess", 0.88
        body, facts, sources = _answer_bess(core)
    elif _match(text, _SAFETY_PATTERNS):
        intent, confidence = "safety", 0.9
        body, facts, sources = _answer_safety(core)
    elif _match(text, _HELP_PATTERNS):
        intent, confidence = "help", 0.9
        body, facts, sources = _answer_help()
    else:
        intent, confidence = "status", 0.82
        body, facts, sources = _answer_status(core)

    polished = _llm_polish(question, body)
    return {
        "question": question,
        "intent": intent,
        "answer": body,
        "polished": polished,
        "facts": facts,
        "sources": sources,
        "confidence": confidence,
        "suggestions": SUGGESTED_QUESTIONS,
        "llm": polished is not None,
    }
