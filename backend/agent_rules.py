"""Deterministic, explainable reasoning rules for the GridBalance AI Ops Agent.

Pure functions over a plain telemetry context so both the FastAPI control core and the
static browser demo can share the same decision model (mirrored in `frontend/agent-rules.js`).
Every rule returns the evidence it used plus a confidence score, and never mutates state.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from shared.models import utc_now_iso

IEC_MIN_A = 6.0
IEC_MAX_A = 32.0
FEEDER_HARD_CAP_A = 99.0
BESS_MAX_DISCHARGE_A = 20.0
AUTO_CONFIDENCE_FLOOR = 0.80

AUTO_SAFE_ACTIONS = frozenset(
    {
        "set_fleet_cap",
        "clear_fleet_cap",
        "set_bess_discharge",
        "enable_auto_bess",
        "enable_auto_thermal",
        "rebalance_phases",
        "set_mode", "reset_evse",
    }
)

SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2, "ok": 3}


@dataclass(frozen=True)
class AgentThresholds:
    """Tunable rule thresholds.

    Defaults reproduce the original hard-coded values one-for-one, so the static browser demo and
    the existing behaviour are unchanged. Tests and demos can inject a variant instead of editing
    the rule bodies.
    """

    voltage_sag_v: float = 380.0
    voltage_critical_v: float = 372.0
    voltage_swell_v: float = 415.0
    thermal_knee_c: float = 65.0
    thermal_critical_c: float = 80.0
    headroom_warn_a: float = 12.0
    headroom_crit_a: float = 6.0
    imbalance_a: float = 20.0
    bess_peak_load_a: float = 50.0
    bess_min_soc_pct: float = 25.0
    bess_idle_a: float = 10.0
    release_headroom_a: float = 25.0
    offpeak_headroom_a: float = 20.0
    savings_pct: float = 10.0
    near_miss_margin: float = 0.15


THRESHOLDS = AgentThresholds()


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def make_insight(
    insight_id: str,
    severity: str,
    title: str,
    rationale: str,
    confidence: float,
    action: Optional[dict[str, Any]] = None,
    evidence: Optional[dict[str, Any]] = None,
    impact_a: float = 0.0,
) -> dict[str, Any]:
    """Build a serialisable insight in the exact shape the REST API and Web UI expect."""
    return {
        "id": insight_id,
        "severity": severity,
        "title": title,
        "rationale": rationale,
        "confidence": round(clamp(confidence, 0.0, 1.0), 2),
        "action": action,
        "evidence": evidence or {},
        "impact_a": round(impact_a, 2),
        "auto_ok": bool(
            action
            and action.get("kind") in AUTO_SAFE_ACTIONS
            and confidence >= AUTO_CONFIDENCE_FLOOR
            and (severity in ("critical", "warning") or action.get("kind") in ("clear_fleet_cap", "enable_auto_bess"))
        ),
        "created_at": utc_now_iso(),
    }


def finalise_insight(insight: dict[str, Any]) -> dict[str, Any]:
    """Recompute ``auto_ok`` after confidence has been recalibrated by outcome memory."""
    action = insight.get("action")
    insight["auto_ok"] = bool(
        action
        and action.get("kind") in AUTO_SAFE_ACTIONS
        and float(insight.get("confidence", 0.0)) >= AUTO_CONFIDENCE_FLOOR
        and (insight.get("severity") in ("critical", "warning") or action.get("kind") in ("clear_fleet_cap", "enable_auto_bess"))
    )
    return insight


def build_insights(
    ctx: dict[str, Any], thresholds: Optional[AgentThresholds] = None
) -> list[dict[str, Any]]:
    """Rank every applicable rule by severity and confidence."""
    th = thresholds or THRESHOLDS
    insights: list[dict[str, Any]] = []
    eff_limit = float(ctx["eff_limit_a"])
    headroom = float(ctx["headroom_a"])
    forecast = ctx.get("forecast") or {}
    predicted_5m = float(forecast.get("predicted_base_5m_a", ctx["net_base_a"]))
    risk = str(forecast.get("congestion_risk", "low"))
    voltage = float(ctx["voltage_v"])
    base_load = float(ctx["base_load_a"])

    # R1 / R2 — Voltage envelope protection.
    if voltage < th.voltage_sag_v:
        target_cap = round(min(eff_limit, FEEDER_HARD_CAP_A), 1)
        insights.append(
            make_insight(
                "R1-voltage-sag",
                "critical" if voltage < th.voltage_critical_v else "warning",
                f"Grid voltage sag at {voltage:.1f} V",
                (
                    f"Measured {voltage:.1f} V is below the {th.voltage_sag_v:.0f} V statutory floor. Holding the feeder at "
                    f"{target_cap:.1f} A protects EVSE rectifiers from over-current damage until voltage recovers."
                ),
                confidence=0.96,
                action={
                    "kind": "set_fleet_cap",
                    "label": f"Cap feeder at {target_cap:.1f} A",
                    "params": {"cap_a": target_cap},
                },
                evidence={"voltage_v": voltage, "nominal_v": 400.0},
                impact_a=max(0.0, FEEDER_HARD_CAP_A - target_cap),
            )
        )
    elif voltage > th.voltage_swell_v:
        target_cap = round(min(eff_limit, float(ctx["net_base_a"]) + 30.0), 1)
        insights.append(
            make_insight(
                "R2-voltage-swell",
                "warning",
                f"Grid voltage swell at {voltage:.1f} V",
                (
                    f"Voltage above {th.voltage_swell_v:.0f} V raises apparent power on every EVSE. Capping the feeder at "
                    f"{target_cap:.1f} A keeps the transformer inside its insulation envelope."
                ),
                confidence=0.82,
                action={
                    "kind": "set_fleet_cap",
                    "label": f"Cap feeder at {target_cap:.1f} A",
                    "params": {"cap_a": max(IEC_MIN_A, target_cap)},
                },
                evidence={"voltage_v": voltage},
            )
        )

    # R3 — Transformer thermal guard automation.
    if float(ctx["temp_c"]) > th.thermal_knee_c and not ctx["auto_thermal"]:
        insights.append(
            make_insight(
                "R3-thermal-guard",
                "critical" if float(ctx["temp_c"]) > th.thermal_critical_c else "warning",
                f"Transformer at {float(ctx['temp_c']):.1f} °C — derating not automated",
                (
                    f"Top-oil temperature crossed the {th.thermal_knee_c:.0f} °C derating knee but the thermal drift model is off. "
                    "Enabling it lets the feeder limit follow the IEC 60076 load curve automatically instead "
                    "of relying on an operator."
                ),
                confidence=0.95,
                action={
                    "kind": "enable_auto_thermal",
                    "label": "Enable Auto Thermal Guard",
                    "params": {"enabled": True},
                },
                evidence={"transformer_temp_c": float(ctx["temp_c"]), "knee_c": th.thermal_knee_c},
            )
        )

    # R4 — Five-minute congestion look-ahead.
    if headroom < th.headroom_warn_a or risk == "high":
        target_cap = round(clamp(predicted_5m + max(8.0, 0.25 * headroom), IEC_MIN_A, FEEDER_HARD_CAP_A), 1)
        # A cap equal to (or above) the live envelope changes nothing, so offer advice only.
        tightens = target_cap < eff_limit - 0.1
        lead = (
            f"Live headroom is {headroom:.1f} A and the moving-average forecaster projects "
            f"{predicted_5m:.1f} A of base load within 5 minutes ({risk} risk)."
        )
        tail = (
            f"Reserving a {target_cap:.1f} A fleet cap keeps total demand under {FEEDER_HARD_CAP_A:.0f} A."
            if tightens
            else f"The feeder already sits at its {eff_limit:.1f} A envelope, so a fleet cap would "
            "change nothing; shift flexible load instead."
        )
        insights.append(
            make_insight(
                "R4-congestion",
                "critical" if headroom < th.headroom_crit_a else "warning",
                f"Feeder congestion predicted in 5 min ({predicted_5m:.1f} A base)",
                f"{lead} {tail}",
                confidence=0.92 if risk == "high" else 0.85,
                action=(
                    {
                        "kind": "set_fleet_cap",
                        "label": f"Reserve {target_cap:.1f} A fleet cap",
                        "params": {"cap_a": target_cap},
                    }
                    if tightens
                    else None
                ),
                evidence={"headroom_a": headroom, "predicted_base_5m_a": predicted_5m, "congestion_risk": risk},
                impact_a=(
                    max(0.0, float(ctx["net_base_a"]) + IEC_MAX_A * int(ctx["active_count"]) - target_cap)
                    if tightens
                    else 0.0
                ),
            )
        )

    # R5 — Three-phase imbalance.
    if float(ctx["imbalance_a"]) > th.imbalance_a:
        insights.append(
            make_insight(
                "R5-phase-imbalance",
                "warning",
                f"3-phase imbalance {float(ctx['imbalance_a']):.1f} A (> {th.imbalance_a:.0f} A)",
                (
                    "Single-phase vehicles are stacked on the same phase. Round-robin re-assignment across "
                    "L1/L2/L3 cuts neutral current without touching the total energy budget."
                ),
                confidence=0.88,
                action={"kind": "rebalance_phases", "label": "Auto-balance L1 / L2 / L3", "params": {}},
                evidence={"imbalance_a": float(ctx["imbalance_a"])},
            )
        )

    # R6 — Tariff-aware BESS peak shaving.
    if (
        ctx["tariff_tier"] == "peak"
        and base_load > th.bess_peak_load_a
        and float(ctx["bess_soc_pct"]) > th.bess_min_soc_pct
        and float(ctx["bess_a"]) < th.bess_idle_a
        and not ctx["auto_bess"]
    ):
        insights.append(
            make_insight(
                "R6-bess-peak-shave",
                "warning",
                f"Peak tariff {float(ctx['tariff_rate']):.2f} TL/kWh — BESS idle at {float(ctx['bess_soc_pct']):.0f}% SoC",
                (
                    "Discharging the stationary battery during the EPDK peak window shaves the most expensive "
                    "kWh of the day and simultaneously frees feeder headroom for EVs."
                ),
                confidence=0.86,
                action={"kind": "set_bess_discharge", "label": "Discharge BESS at 15 A", "params": {"amps": 15.0}},
                evidence={
                    "tariff_tier": ctx["tariff_tier"],
                    "tariff_rate_tl": float(ctx["tariff_rate"]),
                    "bess_soc_pct": float(ctx["bess_soc_pct"]),
                },
                impact_a=5.0,
            )
        )

    # R7 — Solar surplus capture.
    if (
        float(ctx["solar_a"]) > base_load
        and float(ctx["bess_soc_pct"]) < 95.0
        and not ctx["auto_bess"]
    ):
        surplus = float(ctx["solar_a"]) - base_load
        insights.append(
            make_insight(
                "R7-solar-capture",
                "info",
                f"{surplus:.1f} A solar surplus is being exported",
                (
                    "Auto-BESS stores the midday PV surplus instead of exporting it at a low feed-in tariff, "
                    "so the same kWh can displace peak-hour imports later."
                ),
                confidence=0.80,
                action={"kind": "enable_auto_bess", "label": "Enable Auto BESS capture", "params": {"enabled": True}},
                evidence={"solar_a": float(ctx["solar_a"]), "base_load_a": base_load},
            )
        )

    # R8 — Release a temporary agent cap once risk clears.
    if (
        ctx["fleet_cap_a"] is not None
        and not ctx.get("admin_override")
        and headroom > th.release_headroom_a
        and risk == "low"
        and float(ctx["temp_c"]) <= th.thermal_knee_c
    ):
        insights.append(
            make_insight(
                "R8-release-cap",
                "info",
                f"Agent cap {float(ctx['fleet_cap_a']):.1f} A is no longer required",
                (
                    f"Headroom recovered to {headroom:.1f} A with low congestion risk, so the temporary fleet "
                    "cap can be released to restore full charging speed."
                ),
                confidence=0.90,
                action={"kind": "clear_fleet_cap", "label": "Release agent fleet cap", "params": {}},
                evidence={"headroom_a": headroom, "congestion_risk": risk},
            )
        )

    # R9 — Off-peak cost-optimal dispatch.
    if (
        ctx["tariff_tier"] == "off_peak"
        and headroom > th.offpeak_headroom_a
        and int(ctx["active_count"]) > 0
        and ctx["allocation_mode"] != "soc_priority"
    ):
        insights.append(
            make_insight(
                "R9-offpeak-priority",
                "info",
                f"Off-peak window ({float(ctx['tariff_rate']):.2f} TL/kWh) with {headroom:.1f} A headroom",
                (
                    "Cheapest energy of the day: switching to SoC-Priority water-filling drains the "
                    "lowest-SoC vehicles first while the tariff is low."
                ),
                confidence=0.75,
                action={"kind": "set_mode", "label": "Switch to SoC-Priority", "params": {"mode": "soc_priority"}},
                evidence={"tariff_tier": ctx["tariff_tier"], "headroom_a": headroom},
            )
        )

    # R10 — Offline charger recovery.
    offline = ctx.get("offline_evses") or []
    if offline:
        evse_id = offline[0]
        insights.append(
            make_insight(
                "R10-offline-recovery",
                "warning",
                f"{evse_id} is OFFLINE (LWT / heartbeat loss)",
                (
                    "A soft OCPP reset re-establishes the WebSocket and clears the stale reservation. "
                    "The 6 A IEC floor already protects the feeder in the meantime."
                ),
                confidence=0.85,
                action={"kind": "reset_evse", "label": f"Soft reset {evse_id}", "params": {"evse_id": evse_id}},
                evidence={"offline_evses": offline},
            )
        )

    # R11 — Predictive schedule cannot reach every target SoC before departure.
    plan = ctx.get("plan") or {}
    if int(plan.get("evs_planned") or 0) > 0 and not bool(plan.get("all_feasible", True)):
        infeasible = plan.get("infeasible") or []
        shortfall = float(plan.get("shortfall_kwh") or 0.0)
        insights.append(
            make_insight(
                "R11-plan-infeasible",
                "warning",
                f"{len(infeasible)} vehicle(s) cannot reach target SoC before departure",
                (
                    f"The 24 h cost-aware plan leaves {shortfall:.1f} kWh unmet for "
                    f"{', '.join(infeasible) or 'the fleet'} inside the current headroom. SoC-Priority "
                    "water-filling serves the earliest departures first instead of splitting the deficit "
                    "evenly across every charger."
                ),
                confidence=0.84,
                action={
                    "kind": "set_mode",
                    "label": "Prioritise earliest departures (SoC-Priority)",
                    "params": {"mode": "soc_priority"},
                },
                evidence={
                    "infeasible_evses": infeasible,
                    "shortfall_kwh": round(shortfall, 2),
                    "planned_peak_a": float(plan.get("peak_planned_total_a") or 0.0),
                    "headroom_a": headroom,
                },
            )
        )

    # R12 — The forecast says charging can simply wait for a cheaper window.
    elif float(plan.get("savings_pct") or 0.0) >= th.savings_pct and ctx["tariff_tier"] != "off_peak":
        peak_hour = plan.get("peak_slot_hour")
        when = f"{int(peak_hour):02d}:{int(round((float(peak_hour) % 1) * 60)):02d}" if peak_hour is not None else "later"
        insights.append(
            make_insight(
                "R12-plan-savings",
                "info",
                f"Shifting EV load saves {float(plan.get('savings_tl') or 0.0):.2f} TL "
                f"({float(plan.get('savings_pct') or 0.0):.1f}%)",
                (
                    f"Charging immediately (peak {when}, {float(plan.get('peak_planned_total_a') or 0.0):.1f} A) "
                    f"costs {float(plan.get('asap_cost_tl') or 0.0):.2f} TL against "
                    f"{float(plan.get('planned_cost_tl') or 0.0):.2f} TL when the ML forecast is followed. "
                    "This is advisory: the 2 s balancer still owns the PWM duty cycle."
                ),
                confidence=0.8,
                evidence={
                    "savings_tl": float(plan.get("savings_tl") or 0.0),
                    "savings_pct": float(plan.get("savings_pct") or 0.0),
                    "planned_peak_a": float(plan.get("peak_planned_total_a") or 0.0),
                    "peak_slot_hour": peak_hour,
                    "tariff_tier": ctx["tariff_tier"],
                },
            )
        )

    if not insights:
        insights.append(
            make_insight(
                "R0-healthy",
                "ok",
                "Feeder healthy — no action required",
                (
                    f"Headroom {headroom:.1f} A, transformer {float(ctx['temp_c']):.1f} °C, "
                    f"voltage {voltage:.1f} V, congestion risk {risk}. The 2 s closed loop is already "
                    "inside every KPI target."
                ),
                confidence=0.99,
                evidence={"headroom_a": headroom, "congestion_risk": risk},
            )
        )

    insights.sort(key=lambda i: (SEVERITY_RANK.get(i["severity"], 9), -i["confidence"]))
    return insights


def collect_near_misses(
    ctx: dict[str, Any],
    insights: list[dict[str, Any]],
    thresholds: Optional[AgentThresholds] = None,
) -> list[dict[str, Any]]:
    """List rules that stayed silent but came close to firing.

    Operators trust an agent more when it explains the decision it *did not* take, so each near
    miss reports the metric, the threshold, and how far away it was.
    """
    th = thresholds or THRESHOLDS
    fired = {i["id"] for i in insights}
    margin = th.near_miss_margin
    headroom = float(ctx["headroom_a"])
    voltage = float(ctx["voltage_v"])
    temp = float(ctx["temp_c"])
    imbalance = float(ctx["imbalance_a"])
    base_load = float(ctx["base_load_a"])
    checks: list[dict[str, Any]] = []

    if "R1-voltage-sag" not in fired and th.voltage_sag_v <= voltage < th.voltage_sag_v * (1.0 + margin):
        checks.append(_near_miss("R1-voltage-sag", "voltage_v", voltage, th.voltage_sag_v, "headroom"))

    if "R2-voltage-swell" not in fired and voltage > th.voltage_swell_v * (1.0 - margin):
        checks.append(_near_miss("R2-voltage-swell", "voltage_v", voltage, th.voltage_swell_v, "above"))

    if "R3-thermal-guard" not in fired and not ctx["auto_thermal"] and th.thermal_knee_c * (1.0 - margin) < temp <= th.thermal_knee_c:
        checks.append(_near_miss("R3-thermal-guard", "transformer_temp_c", temp, th.thermal_knee_c, "headroom"))

    if "R4-congestion" not in fired and headroom < th.headroom_warn_a * (1.0 + margin):
        checks.append(_near_miss("R4-congestion", "headroom_a", headroom, th.headroom_warn_a, "headroom"))

    if "R5-phase-imbalance" not in fired and imbalance > th.imbalance_a * (1.0 - margin):
        checks.append(_near_miss("R5-phase-imbalance", "imbalance_a", imbalance, th.imbalance_a, "above"))

    if (
        "R6-bess-peak-shave" not in fired
        and ctx["tariff_tier"] == "peak"
        and not ctx["auto_bess"]
        and base_load > th.bess_peak_load_a * (1.0 - margin)
    ):
        checks.append(_near_miss("R6-bess-peak-shave", "base_load_a", base_load, th.bess_peak_load_a, "above"))

    return checks


def _near_miss(rule_id: str, metric: str, value: float, threshold: float, direction: str) -> dict[str, Any]:
    # "headroom" rules fire when the metric drops below the threshold; "above" rules fire when it
    # climbs over it. The gap is always the positive distance that is still left to cover.
    if direction == "headroom":
        gap = max(0.0, value - threshold)
    else:
        gap = max(0.0, threshold - value)
    text = f"{metric}={value:.1f} vs threshold {threshold:.1f}"
    return {
        "rule_id": rule_id,
        "metric": metric,
        "value": round(value, 2),
        "threshold": round(threshold, 2),
        "gap": round(gap, 2),
        "detail": text,
    }
