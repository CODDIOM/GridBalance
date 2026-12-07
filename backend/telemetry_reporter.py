"""Reporting helpers for ControlCoreState (billing, analytics, audit bundle, Prometheus metrics)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.load_balancer import evse_phases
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
    for s in sessions:
        bucket = per_evse.setdefault(s["evse_id"], {"energy_kwh": 0.0, "cost_tl": 0.0, "sessions": 0})
        bucket["energy_kwh"] = round(bucket["energy_kwh"] + float(s.get("energy_kwh", 0.0)), 3)
        bucket["cost_tl"] = round(bucket["cost_tl"] + float(s.get("cost_tl", 0.0)), 2)
        bucket["sessions"] += 1
    tier, rate = core._tou_tariff()
    return {
        "tariff_tier": tier,
        "tariff_rate_per_kwh": rate,
        "total_energy_kwh": round(core.total_energy_kwh, 3),
        "estimated_cost_saved_tl": round(core.estimated_cost_saved_tl, 2),
        "projected_monthly_savings_tl": round(core.estimated_cost_saved_tl * 30.0, 2),
        "per_evse": per_evse,
    }


def build_analytics(core: ControlCoreState) -> dict:
    sessions = core.db.list_sessions(limit=100)
    evse_list = [core.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
    effective_limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    phase_util = {
        p: round(
            min(
                100.0,
                ((core.base_load_a + sum(e.current_a for e in evse_list if p in evse_phases(e))) / max(1.0, effective_limit))
                * 100.0,
            ),
            1,
        )
        for p in ("L1", "L2", "L3")
    }
    managed_total = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a) + sum(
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
            "site_id": GRID_CONFIG.site_id,
            "feeder_limit_a": GRID_CONFIG.feeder_limit_a,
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


def format_prometheus_metrics(core: ControlCoreState) -> str:
    evse_list = [core.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
    net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a)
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
    return "\n".join(lines) + "\n"
