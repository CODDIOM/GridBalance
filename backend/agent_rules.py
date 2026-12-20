"""Deterministic, explainable reasoning rules for the GridBalance AI Ops Agent.

Pure functions over a plain telemetry context so both the FastAPI control core and the
static browser demo can share the same decision model (mirrored in `frontend/agent-rules.js`).
Every rule returns the evidence it used plus a confidence score, and never mutates state.
"""

from __future__ import annotations

from typing import Any, Optional

from backend.agent_rule_utils import (
    AUTO_CONFIDENCE_FLOOR,
    AUTO_SAFE_ACTIONS,
    FEEDER_HARD_CAP_A,
    IEC_MAX_A,
    IEC_MIN_A,
    SEVERITY_RANK,
    THRESHOLDS,
    AgentThresholds,
    clamp,
    make_insight,
)
from backend.agent_rule_utils import (
    BESS_MAX_DISCHARGE_A as BESS_MAX_DISCHARGE_A,
)


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _i(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def finalise_insight(insight: dict[str, Any]) -> dict[str, Any]:
    """Recompute ``auto_ok`` after confidence has been recalibrated by outcome memory."""
    action = insight.get("action")
    insight["auto_ok"] = bool(
        action
        and action.get("kind") in AUTO_SAFE_ACTIONS
        and _f(insight.get("confidence", 0.0)) >= AUTO_CONFIDENCE_FLOOR
        and (insight.get("severity") in ("critical", "warning") or action.get("kind") in ("clear_fleet_cap", "enable_auto_bess"))
    )
    return insight


def build_insights(
    ctx: dict[str, Any], thresholds: Optional[AgentThresholds] = None
) -> list[dict[str, Any]]:
    """Rank every applicable rule by severity and confidence."""
    th = thresholds or THRESHOLDS
    ctx = ctx or {}
    insights: list[dict[str, Any]] = []
    eff_limit = _f(ctx.get("eff_limit_a", 100.0))
    headroom = _f(ctx.get("headroom_a", 0.0))
    forecast = ctx.get("forecast") or {}
    predicted_5m = _f(forecast.get("predicted_base_5m_a", ctx.get("net_base_a", 0.0)))
    risk = str(forecast.get("congestion_risk", "low"))
    voltage = _f(ctx.get("voltage_v", 400.0))
    base_load = _f(ctx.get("base_load_a", 0.0))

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
        target_cap = round(min(eff_limit, _f(ctx.get("net_base_a", 0.0)) + 30.0), 1)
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
    if _f(ctx.get("temp_c", 45.0)) > th.thermal_knee_c and not ctx.get("auto_thermal", False):
        insights.append(
            make_insight(
                "R3-thermal-guard",
                "critical" if _f(ctx.get("temp_c", 45.0)) > th.thermal_critical_c else "warning",
                f"Transformer at {_f(ctx.get('temp_c', 45.0)):.1f} °C — derating not automated",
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
                evidence={"transformer_temp_c": _f(ctx.get("temp_c", 45.0)), "knee_c": th.thermal_knee_c},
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
                    max(0.0, _f(ctx.get("net_base_a", 0.0)) + IEC_MAX_A * _i(ctx.get("active_count", 0)) - target_cap)
                    if tightens
                    else 0.0
                ),
            )
        )

    # R5 — Three-phase imbalance.
    if _f(ctx.get("imbalance_a", 0.0)) > th.imbalance_a:
        insights.append(
            make_insight(
                "R5-phase-imbalance",
                "warning",
                f"3-phase imbalance {_f(ctx.get('imbalance_a', 0.0)):.1f} A (> {th.imbalance_a:.0f} A)",
                (
                    "Single-phase vehicles are stacked on the same phase. Round-robin re-assignment across "
                    "L1/L2/L3 cuts neutral current without touching the total energy budget."
                ),
                confidence=0.88,
                action={"kind": "rebalance_phases", "label": "Auto-balance L1 / L2 / L3", "params": {}},
                evidence={"imbalance_a": _f(ctx.get("imbalance_a", 0.0))},
            )
        )

    # R6 — Tariff-aware BESS peak shaving.
    if (
        ctx.get("tariff_tier", "standard") == "peak"
        and base_load > th.bess_peak_load_a
        and _f(ctx.get("bess_soc_pct", 80.0)) > th.bess_min_soc_pct
        and _f(ctx.get("bess_a", 0.0)) < th.bess_idle_a
        and not ctx.get("auto_bess", False)
    ):
        insights.append(
            make_insight(
                "R6-bess-peak-shave",
                "warning",
                f"Peak tariff {_f(ctx.get('tariff_rate', 3.2)):.2f} TL/kWh — BESS idle at {_f(ctx.get('bess_soc_pct', 0.0)):.0f}% SoC",
                (
                    "Discharging the stationary battery during the EPDK peak window shaves the most expensive "
                    "kWh of the day and simultaneously frees feeder headroom for EVs."
                ),
                confidence=0.86,
                action={"kind": "set_bess_discharge", "label": "Discharge BESS at 15 A", "params": {"amps": 15.0}},
                evidence={
                    "tariff_tier": ctx.get("tariff_tier", "standard"),
                    "tariff_rate_tl": _f(ctx.get("tariff_rate", 3.2)),
                    "bess_soc_pct": _f(ctx.get("bess_soc_pct", 80.0)),
                },
                impact_a=5.0,
            )
        )

    # R7 — Solar surplus capture.
    if (
        _f(ctx.get("solar_a", 0.0)) > base_load
        and _f(ctx.get("bess_soc_pct", 80.0)) < 95.0
        and not ctx.get("auto_bess", False)
    ):
        surplus = _f(ctx.get("solar_a", 0.0)) - base_load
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
                evidence={"solar_a": _f(ctx.get("solar_a", 0.0)), "base_load_a": base_load},
            )
        )

    # R8 — Release a temporary agent cap once risk clears.
    if (
        ctx.get("fleet_cap_a", None) is not None
        and not ctx.get("admin_override")
        and headroom > th.release_headroom_a
        and risk == "low"
        and _f(ctx.get("temp_c", 45.0)) <= th.thermal_knee_c
    ):
        insights.append(
            make_insight(
                "R8-release-cap",
                "info",
                f"Agent cap {_f(ctx.get('fleet_cap_a', 0.0)):.1f} A is no longer required",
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
        ctx.get("tariff_tier", "standard") == "off_peak"
        and headroom > th.offpeak_headroom_a
        and _i(ctx.get("active_count", 0)) > 0
        and ctx.get("allocation_mode", "equal") != "soc_priority"
    ):
        insights.append(
            make_insight(
                "R9-offpeak-priority",
                "info",
                f"Off-peak window ({_f(ctx.get('tariff_rate', 3.2)):.2f} TL/kWh) with {headroom:.1f} A headroom",
                (
                    "Cheapest energy of the day: switching to SoC-Priority water-filling drains the "
                    "lowest-SoC vehicles first while the tariff is low."
                ),
                confidence=0.75,
                action={"kind": "set_mode", "label": "Switch to SoC-Priority", "params": {"mode": "soc_priority"}},
                evidence={"tariff_tier": ctx.get("tariff_tier", "standard"), "headroom_a": headroom},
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
    if _i(plan.get("evs_planned") or 0) > 0 and not bool(plan.get("all_feasible", True)):
        infeasible = plan.get("infeasible") or []
        shortfall = _f(plan.get("shortfall_kwh") or 0.0)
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
                    "planned_peak_a": _f(plan.get("peak_planned_total_a") or 0.0),
                    "headroom_a": headroom,
                },
            )
        )

    # R12 — The forecast says charging can simply wait for a cheaper window.
    elif _f(plan.get("savings_pct") or 0.0) >= th.savings_pct and ctx.get("tariff_tier", "standard") != "off_peak":
        peak_hour = plan.get("peak_slot_hour")
        when = f"{_i(peak_hour):02d}:{_i(round((_f(peak_hour) % 1) * 60)):02d}" if peak_hour is not None else "later"
        insights.append(
            make_insight(
                "R12-plan-savings",
                "info",
                f"Shifting EV load saves {_f(plan.get('savings_tl') or 0.0):.2f} TL "
                f"({_f(plan.get('savings_pct') or 0.0):.1f}%)",
                (
                    f"Charging immediately (peak {when}, {_f(plan.get('peak_planned_total_a') or 0.0):.1f} A) "
                    f"costs {_f(plan.get('asap_cost_tl') or 0.0):.2f} TL against "
                    f"{_f(plan.get('planned_cost_tl') or 0.0):.2f} TL when the ML forecast is followed. "
                    "This is advisory: the 2 s balancer still owns the PWM duty cycle."
                ),
                confidence=0.8,
                evidence={
                    "savings_tl": _f(plan.get("savings_tl") or 0.0),
                    "savings_pct": _f(plan.get("savings_pct") or 0.0),
                    "planned_peak_a": _f(plan.get("peak_planned_total_a") or 0.0),
                    "peak_slot_hour": peak_hour,
                    "tariff_tier": ctx.get("tariff_tier", "standard"),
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
                    f"Headroom {headroom:.1f} A, transformer {_f(ctx.get('temp_c', 45.0)):.1f} °C, "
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
    headroom = _f(ctx.get("headroom_a", 0.0))
    voltage = _f(ctx.get("voltage_v", 400.0))
    temp = _f(ctx.get("temp_c", 45.0))
    imbalance = _f(ctx.get("imbalance_a", 0.0))
    base_load = _f(ctx.get("base_load_a", 0.0))
    checks: list[dict[str, Any]] = []

    if "R1-voltage-sag" not in fired and th.voltage_sag_v <= voltage < th.voltage_sag_v * (1.0 + margin):
        checks.append(_near_miss("R1-voltage-sag", "voltage_v", voltage, th.voltage_sag_v, "headroom"))

    if "R2-voltage-swell" not in fired and voltage > th.voltage_swell_v * (1.0 - margin):
        checks.append(_near_miss("R2-voltage-swell", "voltage_v", voltage, th.voltage_swell_v, "above"))

    if "R3-thermal-guard" not in fired and not ctx.get("auto_thermal", False) and th.thermal_knee_c * (1.0 - margin) < temp <= th.thermal_knee_c:
        checks.append(_near_miss("R3-thermal-guard", "transformer_temp_c", temp, th.thermal_knee_c, "headroom"))

    if "R4-congestion" not in fired and headroom < th.headroom_warn_a * (1.0 + margin):
        checks.append(_near_miss("R4-congestion", "headroom_a", headroom, th.headroom_warn_a, "headroom"))

    if "R5-phase-imbalance" not in fired and imbalance > th.imbalance_a * (1.0 - margin):
        checks.append(_near_miss("R5-phase-imbalance", "imbalance_a", imbalance, th.imbalance_a, "above"))

    if (
        "R6-bess-peak-shave" not in fired
        and ctx.get("tariff_tier", "standard") == "peak"
        and not ctx.get("auto_bess", False)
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
