"""Reporting helpers for ControlCoreState (billing, analytics, audit bundle, Prometheus metrics)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING

from backend.agent_memory import summarise
from backend.backup import BACKUP_PREFIX
from backend.load_balancer import evse_phases
from backend.ml_forecaster import load_model
from backend.settings import backup_directory, backup_interval_hours
from backend.smart_planner import build_plan, current_hour
from shared.config import GRID_CONFIG, three_phase_kw
from shared.models import EVSEStatus, utc_now_iso

if TYPE_CHECKING:
    from backend.control_core import ControlCoreState


def build_billing(core: ControlCoreState) -> dict:
    sessions = core.db.list_sessions(limit=200)
    per_evse: dict[str, dict] = {
        f"evse-{i}": {"energy_kwh": 0.0, "cost_tl": 0.0, "sessions": 0}
        for i in range(1, GRID_CONFIG.evse_count + 1)
    }
    total_session_cost_tl = 0.0
    for s in sessions:
        if not isinstance(s, dict):
            continue
        evse_id = s.get("evse_id")
        if not evse_id:
            continue
        bucket = per_evse.setdefault(str(evse_id), {"energy_kwh": 0.0, "cost_tl": 0.0, "sessions": 0})
        try:
            energy = float(s.get("energy_kwh", 0.0))
            cost = float(s.get("cost_tl", 0.0))
        except (TypeError, ValueError):
            energy = 0.0
            cost = 0.0
        bucket["energy_kwh"] = round(bucket["energy_kwh"] + energy, 3)
        bucket["cost_tl"] = round(bucket["cost_tl"] + cost, 2)
        bucket["sessions"] += 1
        total_session_cost_tl += cost
    tier, rate = core._tou_tariff()
    return {
        "tariff_tier": tier,
        "tariff_rate_per_kwh": rate,
        "total_energy_kwh": round(core.total_energy_kwh, 3),
        "total_session_cost_tl": round(total_session_cost_tl, 2),
        "estimated_cost_saved_tl": round(core.estimated_cost_saved_tl, 2),
        "projected_monthly_savings_tl": round(core.estimated_cost_saved_tl * 30.0, 2),
        "co2_avoided_kg": round(core.total_energy_kwh * 0.42, 2),
        "co2_avoided_trees_eq": round(core.total_energy_kwh * 0.42 / 21.0, 3),
        "managed_power_kw": round(core.base_load_a * core.voltage_v * 1.732 / 1000.0, 2),
        "managed_total_a": round(core.base_load_a, 2),
        "bess_discharge_a": round(core.bess_discharge_a, 2),
        "bess_soc_pct": round(core.bess_soc_pct, 1),
        "solar_generation_a": round(core.solar_generation_a, 2),
        "voltage_v": round(core.voltage_v, 1),
        "transformer_temp_c": round(core.transformer_temp_c, 1),
        "frequency_hz": round(50.0 - max(0.0, (400.0 - core.voltage_v) * 0.005), 2),
        "power_factor": 0.98,
        "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2),
        "peak_shaved_a": round(core.peak_shaved_a, 2),
        "per_evse": per_evse,
    }


def build_analytics(core: ControlCoreState) -> dict:
    sessions = core.db.list_sessions(limit=100)
    evse_list = [core.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
    effective_limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    v2g_total = sum(e.v2g_discharge_a for e in evse_list if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE)
    net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g_total)
    phase_util = {
        p: round(
            min(
                100.0,
                ((net_base + sum(e.current_a for e in evse_list if p in evse_phases(e))) / max(1.0, effective_limit))
                * 100.0,
            ),
            1,
        )
        for p in ("L1", "L2", "L3")
    }
    managed_total = net_base + sum(
        e.current_a for e in evse_list
    )
    return {
        "peak_shaved_a": round(core.peak_shaved_a, 2),
        "peak_shaved_kw": three_phase_kw(core.peak_shaved_a, core.voltage_v),
        "feeder_load_factor_pct": round(min(100.0, (managed_total / max(1.0, effective_limit)) * 100.0), 1),
        "active_chargers": sum(1 for e in evse_list if e.status == EVSEStatus.CHARGING),
        "grid_quality_status": core._grid_quality_status(),
        "total_energy_kwh": round(core.total_energy_kwh, 3),
        "co2_avoided_kg": round(core.total_energy_kwh * 0.42, 2),
        "co2_avoided_trees_eq": round((core.total_energy_kwh * 0.42) / 21.0, 3),
        "estimated_cost_saved_tl": round(core.estimated_cost_saved_tl, 2),
        "phase_utilization_pct": phase_util,
        "active_sessions": sum(1 for s in sessions if s.get("status") == "active"),
        "completed_sessions": sum(1 for s in sessions if s.get("status") == "completed"),
        "kpis": core.kpis.model_dump(),
    }


def build_audit_bundle(core: ControlCoreState) -> dict:
    return {
        "generated_at": utc_now_iso(),
        "site_config": {
            "site_id": core.active_site_id,
            "feeder_limit_a": core.feeder_limit_a,
            "effective_feeder_limit_a": core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v),
            "safety_margin_a": core.safety_margin_a,
            "allocation_mode": core.allocation_mode.value,
            "tariff_rates": core.tariff_rates,
        },
        "analytics": build_analytics(core),
        "audit_chain_integrity": core.db.verify_audit_chain(),
        "recent_alerts": [a.model_dump() for a in core.alerts[:25]],
        "sessions": core.db.list_sessions(limit=50),
        "last_ocpp_commands": core.last_commands,
    }


def _backup_snapshot() -> tuple[int, float, int]:
    """Return ``(configured, newest_age_seconds, count)`` for scheduled backups."""
    directory = backup_directory()
    if not directory:
        return 0, -1.0, 0
    folder = Path(directory)
    try:
        files = sorted(
            (p for p in folder.glob(f"{BACKUP_PREFIX}*") if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not files:
            return 1, -1.0, 0
        return 1, round(max(0.0, time.time() - files[0].stat().st_mtime), 1), len(files)
    except OSError:  # unreadable volume: report as configured-but-empty, never break scraping
        return 1, -1.0, 0


def _ai_plan_snapshot(core: ControlCoreState) -> dict[str, float] | None:
    """Compact form of the 24 h predictive schedule for the AI gauges (``None`` when unplannable)."""
    try:
        evses = [e.model_dump(mode="json") for e in core.evses.values()]
        limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        plan = build_plan(
            evses=evses,
            now_hour=current_hour(core),
            current_gross_a=core.base_load_a,
            feeder_limit_a=limit,
            margin_a=core.safety_margin_a,
            tariffs=core.tariff_rates,
            spot_price=core.spot_price_override_tl,
            voltage_v=core.voltage_v,
        )
    except Exception:  # noqa: BLE001 - advisory path, never break scraping
        return None
    summary = plan.get("summary") if isinstance(plan, dict) else {}
    if not isinstance(summary, dict):
        summary = {}
    evses = plan.get("evses", []) if isinstance(plan, dict) else []
    if not isinstance(evses, list):
        evses = []
    def _f(key: str) -> float:
        try:
            return float(summary.get(key, 0.0))
        except (TypeError, ValueError):
            return 0.0
    shortfall = 0.0
    for v in evses:
        if isinstance(v, dict):
            try:
                shortfall += float(v.get("shortfall_kwh", 0.0))
            except (TypeError, ValueError):
                pass
    return {
        "evs_planned": _f("evs_planned"),
        "planned_cost_tl": _f("planned_cost_tl"),
        "asap_cost_tl": _f("asap_cost_tl"),
        "savings_tl": _f("savings_tl"),
        "savings_pct": _f("savings_pct"),
        "peak_planned_total_a": _f("peak_planned_total_a"),
        "feasible": 1.0 if summary.get("all_feasible") else 0.0,
        "shortfall_kwh": round(shortfall, 2),
    }


def format_prometheus_metrics(core: ControlCoreState) -> str:
    evse_list = [core.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
    v2g_total = sum(e.v2g_discharge_a for e in evse_list if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE)
    net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g_total)
    actual_ev = sum(e.current_a for e in evse_list)
    managed_total = net_base + actual_ev
    eff_limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    headroom = max(0.0, eff_limit - net_base - core.safety_margin_a)
    lines = [
        "# HELP gridbalance_feeder_managed_a Total managed feeder current in Amperes",
        "# TYPE gridbalance_feeder_managed_a gauge",
        f"gridbalance_feeder_managed_a {managed_total:.2f}",
        "# HELP gridbalance_feeder_headroom_a Available EV charging headroom in Amperes",
        "# TYPE gridbalance_feeder_headroom_a gauge",
        f"gridbalance_feeder_headroom_a {headroom:.2f}",
        "# HELP gridbalance_solar_generation_a Solar PV self-consumption offset in Amperes",
        "# TYPE gridbalance_solar_generation_a gauge",
        f"gridbalance_solar_generation_a {core.solar_generation_a:.2f}",
        "# HELP gridbalance_bess_discharge_a Stationary BESS discharge in Amperes",
        "# TYPE gridbalance_bess_discharge_a gauge",
        f"gridbalance_bess_discharge_a {core.bess_discharge_a:.2f}",
        "# HELP gridbalance_exceedance_pct Feeder limit exceedance percentage",
        "# TYPE gridbalance_exceedance_pct gauge",
        f"gridbalance_exceedance_pct {core.kpis.exceedance_pct:.2f}",
        "# HELP gridbalance_throttle_latency_ms Average throttle dispatch latency in ms",
        "# TYPE gridbalance_throttle_latency_ms gauge",
        f"gridbalance_throttle_latency_ms {core.kpis.avg_throttle_latency_ms:.2f}",
        "# HELP gridbalance_total_energy_kwh Cumulative delivered EV energy in kWh",
        "# TYPE gridbalance_total_energy_kwh counter",
        f"gridbalance_total_energy_kwh {core.total_energy_kwh:.4f}",
    ]

    # Operational gauges used by the bundled alert rules (see infra/monitoring/alerts.yml).
    loop_age = core.loop_age_s()
    backup_configured, backup_age, backup_count = _backup_snapshot()
    database_up = 1 if core.db.ping() else 0
    mqtt_connected = 1 if (core.mqtt and core.mqtt.connected) else 0
    lines += [
        "# HELP gridbalance_up Always 1 when the control core answers scrapes",
        "# TYPE gridbalance_up gauge",
        "gridbalance_up 1",
        "# HELP gridbalance_database_up Database reachability (1 healthy, 0 failing)",
        "# TYPE gridbalance_database_up gauge",
        f"gridbalance_database_up {database_up}",
        "# HELP gridbalance_mqtt_connected MQTT broker link state (1 connected, 0 disconnected)",
        "# TYPE gridbalance_mqtt_connected gauge",
        f"gridbalance_mqtt_connected {mqtt_connected}",
        "# HELP gridbalance_control_loop_age_seconds Seconds since the last control cycle",
        "# TYPE gridbalance_control_loop_age_seconds gauge",
        f"gridbalance_control_loop_age_seconds {loop_age if loop_age is not None else -1}",
        "# HELP gridbalance_uptime_seconds Process uptime in seconds",
        "# TYPE gridbalance_uptime_seconds gauge",
        f"gridbalance_uptime_seconds {core.uptime_s()}",
        "# HELP gridbalance_active_evses EVSEs with a connected vehicle",
        "# TYPE gridbalance_active_evses gauge",
        f"gridbalance_active_evses {sum(1 for e in evse_list if e.connected_vehicle)}",
        "# HELP gridbalance_feeder_limit_a Configured per-phase feeder limit in Amperes",
        "# TYPE gridbalance_feeder_limit_a gauge",
        f"gridbalance_feeder_limit_a {core.feeder_limit_a:.2f}",
        "# HELP gridbalance_feeder_effective_limit_a Derated feeder limit after temperature and voltage",
        "# TYPE gridbalance_feeder_effective_limit_a gauge",
        f"gridbalance_feeder_effective_limit_a {eff_limit:.2f}",
        "# HELP gridbalance_total_cycles Completed control loop iterations",
        "# TYPE gridbalance_total_cycles counter",
        f"gridbalance_total_cycles {core.kpis.total_cycles}",
        "# HELP gridbalance_backup_configured Scheduled backup directory configured (1 yes, 0 no)",
        "# TYPE gridbalance_backup_configured gauge",
        f"gridbalance_backup_configured {backup_configured}",
        "# HELP gridbalance_backup_age_seconds Age of the newest scheduled backup (-1 when none)",
        "# TYPE gridbalance_backup_age_seconds gauge",
        f"gridbalance_backup_age_seconds {backup_age}",
        "# HELP gridbalance_backups_count Retained scheduled backup archives",
        "# TYPE gridbalance_backups_count gauge",
        f"gridbalance_backups_count {backup_count}",
        "# HELP gridbalance_backup_interval_seconds Configured backup interval in seconds (0 disabled)",
        "# TYPE gridbalance_backup_interval_seconds gauge",
        f"gridbalance_backup_interval_seconds {round(backup_interval_hours() * 3600)}",
    ]

    # AI Planner gauges: the 24 h cost-aware schedule and the trained model's honest validation error.
    plan = _ai_plan_snapshot(core)
    if plan is not None:
        lines += [
            "# HELP gridbalance_ai_plan_evs_planned Vehicles the predictive schedule is charging",
            "# TYPE gridbalance_ai_plan_evs_planned gauge",
            f"gridbalance_ai_plan_evs_planned {plan['evs_planned']:.0f}",
            "# HELP gridbalance_ai_plan_cost_tl Scheduled energy cost in TRY",
            "# TYPE gridbalance_ai_plan_cost_tl gauge",
            f'gridbalance_ai_plan_cost_tl{{plan="smart"}} {plan["planned_cost_tl"]:.2f}',
            f'gridbalance_ai_plan_cost_tl{{plan="asap"}} {plan["asap_cost_tl"]:.2f}',
            "# HELP gridbalance_ai_plan_savings_tl Cost avoided versus charging immediately in TRY",
            "# TYPE gridbalance_ai_plan_savings_tl gauge",
            f"gridbalance_ai_plan_savings_tl {plan['savings_tl']:.2f}",
            "# HELP gridbalance_ai_plan_savings_pct Relative saving versus charging immediately",
            "# TYPE gridbalance_ai_plan_savings_pct gauge",
            f"gridbalance_ai_plan_savings_pct {plan['savings_pct']:.2f}",
            "# HELP gridbalance_ai_plan_peak_planned_a Peak scheduled EV current in Amperes",
            "# TYPE gridbalance_ai_plan_peak_planned_a gauge",
            f"gridbalance_ai_plan_peak_planned_a {plan['peak_planned_total_a']:.2f}",
            "# HELP gridbalance_ai_plan_feasible Every vehicle reaches its target SoC before departure (1 yes, 0 no)",
            "# TYPE gridbalance_ai_plan_feasible gauge",
            f"gridbalance_ai_plan_feasible {plan['feasible']:.0f}",
            "# HELP gridbalance_ai_plan_shortfall_kwh Energy the schedule cannot deliver before departure",
            "# TYPE gridbalance_ai_plan_shortfall_kwh gauge",
            f"gridbalance_ai_plan_shortfall_kwh {plan['shortfall_kwh']:.2f}",
        ]
    try:
        validation = load_model()["validation"]["mae_overall_a"]
        lines += [
            "# HELP gridbalance_ai_model_mae_a Leave-one-dataset-out base-load MAE by predictor",
            "# TYPE gridbalance_ai_model_mae_a gauge",
            f'gridbalance_ai_model_mae_a{{predictor="hybrid"}} {float(validation["hybrid"]):.2f}',
            f'gridbalance_ai_model_mae_a{{predictor="persistence"}} {float(validation["persistence"]):.2f}',
        ]
    except Exception:  # noqa: BLE001 - a missing model card must not break scraping
        pass

    # Agent gauges: the near-miss trace and the multi-objective learning score from outcome memory.
    agent = getattr(core, "ai_agent", None)
    if agent is not None:
        near = list(getattr(agent, "near_misses", []) or [])
        memory = summarise(getattr(agent, "_last_memory_stats", {}) or {})
        lines += [
            "# HELP gridbalance_agent_near_misses Rules that stayed silent but were close to firing",
            "# TYPE gridbalance_agent_near_misses gauge",
            f"gridbalance_agent_near_misses {len(near)}",
            "# HELP gridbalance_agent_near_miss_gap Metric distance left to the rule threshold",
            "# TYPE gridbalance_agent_near_miss_gap gauge",
        ]
        for miss in near:
            if not isinstance(miss, dict):
                continue
            try:
                gap = float(miss.get("gap", 0.0))
            except (TypeError, ValueError):
                gap = 0.0
            lines.append(
                f'gridbalance_agent_near_miss_gap{{rule="{miss.get("rule_id")}",metric="{miss.get("metric")}"}} '
                f'{gap:.2f}'
            )
        rule_qualities = []
        rule_samples = []
        for rule in memory.get("rules", []) if isinstance(memory, dict) else []:
            if not isinstance(rule, dict):
                continue
            try:
                rule_qualities.append(float(rule.get("quality", 0.0)))
            except (TypeError, ValueError):
                rule_qualities.append(0.0)
            try:
                rule_samples.append(int(rule.get("samples", 0)))
            except (TypeError, ValueError):
                rule_samples.append(0)
        lines += [
            "# HELP gridbalance_agent_rule_quality_min Worst learning score across tracked rules (1 when none)",
            "# TYPE gridbalance_agent_rule_quality_min gauge",
            f"gridbalance_agent_rule_quality_min {min(rule_qualities) if rule_qualities else 1.0:.3f}",
            "# HELP gridbalance_agent_rule_samples_max Largest outcome count across tracked rules",
            "# TYPE gridbalance_agent_rule_samples_max gauge",
            f"gridbalance_agent_rule_samples_max {max(rule_samples) if rule_samples else 0}",
            "# HELP gridbalance_agent_outcomes_total Recorded agent outcomes (applied + dismissed)",
            "# TYPE gridbalance_agent_outcomes_total counter",
            f"gridbalance_agent_outcomes_total {int(memory.get('total_outcomes', 0) if isinstance(memory, dict) else 0)}",
            "# HELP gridbalance_agent_rule_quality Multi-objective learning score per rule (-1 bad, 1 good)",
            "# TYPE gridbalance_agent_rule_quality gauge",
            "# HELP gridbalance_agent_rule_samples Recorded outcomes per rule",
            "# TYPE gridbalance_agent_rule_samples gauge",
            "# HELP gridbalance_agent_rule_success_rate Measured success rate per rule",
            "# TYPE gridbalance_agent_rule_success_rate gauge",
        ]
        for rule in (memory.get("rules", []) if isinstance(memory, dict) else []):
            if not isinstance(rule, dict):
                continue
            try:
                quality = float(rule.get("quality", 0.0))
            except (TypeError, ValueError):
                quality = 0.0
            try:
                samples = int(rule.get("samples", 0))
            except (TypeError, ValueError):
                samples = 0
            labels = f'rule="{rule.get("rule_id")}"'
            lines.append(f"gridbalance_agent_rule_quality{{{labels}}} {quality:.3f}")
            lines.append(f"gridbalance_agent_rule_samples{{{labels}}} {samples}")
            success_rate = rule.get("success_rate")
            if success_rate is not None:
                try:
                    lines.append(f"gridbalance_agent_rule_success_rate{{{labels}}} {float(success_rate):.3f}")
                except (TypeError, ValueError):
                    pass
    return "\n".join(lines) + "\n"
