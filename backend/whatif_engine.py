"""Read-only what-if sandbox for the AI Ops Agent.

Operators (and the agent itself) can ask "what happens if I cap the feeder at 70 A and
discharge the BESS at 15 A?" without touching live state. The simulator re-runs the real
:class:`~backend.load_balancer.LoadBalancer` math on a snapshot of the fleet, so a proposed
plan is evaluated with exactly the same phase-aware water-filling the 2 s loop uses.

Nothing in this module mutates the control core — every EVSE is handled through a Pydantic
copy, so an aborted or rejected scenario can never leak into the live dispatch.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Optional

from backend.load_balancer import evse_phases
from shared.config import GRID_CONFIG, three_phase_kw
from shared.models import AllocationMode, EVSEStatus

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState

MIN_A = GRID_CONFIG.evse_min_current_a
MAX_A = GRID_CONFIG.evse_max_current_a


def _net_base(core: "ControlCoreState", bess_a: float, evses: list[Any]) -> float:
    v2g = sum(
        e.v2g_discharge_a
        for e in evses
        if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE
    )
    return round(max(0.0, core.base_load_a - core.solar_generation_a - bess_a - v2g), 2)


def _phase_loads(net_base_a: float, evses: list[Any], allocations: dict[str, float]) -> dict[str, float]:
    return {
        phase: round(net_base_a + sum(allocations.get(e.evse_id, 0.0) for e in evses if phase in evse_phases(e)), 1)
        for phase in ("L1", "L2", "L3")
    }


def _evaluate(
    core: "ControlCoreState",
    evses: list[Any],
    cap_a: Optional[float],
    bess_a: float,
    mode: AllocationMode,
) -> dict[str, Any]:
    """Simulate one plan and return load, safety and cost metrics."""
    natural = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    ceiling = min(core.feeder_limit_a, natural) if natural is not None else core.feeder_limit_a
    effective = round(min(ceiling, cap_a), 1) if cap_a is not None else (natural if natural is not None else core.feeder_limit_a)
    net_base = _net_base(core, bess_a, evses)
    tariff_tier, rate = core._tou_tariff()  # noqa: SLF001 - read-only tariff probe

    result = core.load_balancer.compute_allocations(
        base_load_a=net_base,
        evses=evses,
        mode=mode,
        feeder_limit_override_a=effective,
    )
    total = round(net_base + result.managed_ev_load_a, 2)
    margin = core.safety_margin_a
    breach = total > effective - margin + 0.05
    allocations = result.allocations
    phase_loads = _phase_loads(net_base, evses, allocations)
    imbalance = round(max(phase_loads.values()) - min(phase_loads.values()), 1)

    eligible = [
        e
        for e in evses
        if e.connected_vehicle
        and not (e.v2g_enabled and e.v2g_discharge_a > 0.0)
        and e.status not in (EVSEStatus.IDLE, EVSEStatus.FULL, EVSEStatus.OFFLINE)
    ]
    unmanaged_ev = len(eligible) * MAX_A
    unmanaged_total = round(net_base + unmanaged_ev, 2)
    shaved = round(max(0.0, unmanaged_total - max(total, effective)), 2)

    if total > effective:
        verdict = "violation"
    elif breach:
        verdict = "tight"
    else:
        verdict = "safe"

    # 1 h at the simulated operating point, priced with the live ToU tariff.
    energy_kwh = round(three_phase_kw(total, core.voltage_v), 2)
    return {
        "verdict": verdict,
        "effective_limit_a": effective,
        "natural_limit_a": natural,
        "net_base_a": net_base,
        "managed_ev_load_a": result.managed_ev_load_a,
        "total_a": total,
        "headroom_a": round(max(0.0, effective - margin - total), 2),
        "margin_headroom_a": round(effective - margin - total, 2),
        "exceedance": breach,
        "bess_discharge_a": round(bess_a, 1),
        "bess_soc_after_1h_pct": round(
            max(15.0, core.bess_soc_pct - (bess_a * 3600.0) / (100.0 * 3600.0) * 100.0), 1
        ),
        "allocation_mode": mode.value,
        "phase_loads_a": phase_loads,
        "phase_imbalance_a": imbalance,
        "paused_evses": result.paused_ids,
        "unmanaged_ev_load_a": round(unmanaged_ev, 2),
        "unmanaged_total_a": unmanaged_total,
        "peak_shaved_a": shaved,
        "energy_kwh_per_hour": energy_kwh,
        "cost_tl_per_hour": round(energy_kwh * rate, 2),
        "tariff_tier": tariff_tier,
        "tariff_rate_per_kwh": rate,
        "allocations": {k: round(v, 1) for k, v in allocations.items()},
    }


def _rebalanced(core: "ControlCoreState", evses: list[Any]) -> list[Any]:
    """Round-robin single-phase EVs across L1/L2/L3 on detached copies."""
    phases = ("L1", "L2", "L3")
    idx = 0
    copies: list[Any] = []
    for evse in sorted(evses, key=lambda e: e.evse_id):
        if evse.phases == 1:
            copies.append(evse.model_copy(update={"assigned_phase": phases[idx % 3]}))
            idx += 1
        else:
            copies.append(evse.model_copy())
    return copies


def simulate(core: "ControlCoreState", options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate a proposed plan against the current live state.

    ``options`` keys: ``cap_a`` (None = no temporary cap), ``bess_discharge_a``,
    ``allocation_mode`` and ``rebalance_phases``.
    """
    if not isinstance(options, dict):
        options = {}
    evses = [core.evses[f"evse-{i}"].model_copy() for i in range(1, GRID_CONFIG.evse_count + 1)]
    mode_name = str(options.get("allocation_mode") or core.allocation_mode.value)
    try:
        mode = AllocationMode(mode_name)
    except ValueError:
        mode = core.allocation_mode
        mode_name = mode.value

    cap = options.get("cap_a", core.agent_cap_a)
    if cap is not None:
        try:
            numeric = float(cap)
            if not math.isfinite(numeric):
                raise ValueError("non-finite")
            cap = round(max(MIN_A, min(numeric, core.feeder_limit_a)), 1)
        except (TypeError, ValueError):
            cap = core.agent_cap_a
    try:
        bess = float(options.get("bess_discharge_a", core.bess_discharge_a))
    except (TypeError, ValueError):
        bess = core.bess_discharge_a
    bess = round(max(0.0, min(20.0, bess)), 1) if math.isfinite(bess) else core.bess_discharge_a

    before = _evaluate(core, evses, core.agent_cap_a, core.bess_discharge_a, core.allocation_mode)
    target = _rebalanced(core, evses) if options.get("rebalance_phases") else evses
    after = _evaluate(core, target, cap, bess, mode)

    per_evse = [
        {
            "evse_id": e.evse_id,
            "phase": str(e.assigned_phase),
            "phases": e.phases,
            "before_a": before["allocations"].get(e.evse_id, 0.0),
            "after_a": after["allocations"].get(e.evse_id, 0.0),
            "delta_a": round(after["allocations"].get(e.evse_id, 0.0) - before["allocations"].get(e.evse_id, 0.0), 1),
        }
        for e in target
    ]

    notes: list[str] = []
    if after["verdict"] == "violation":
        notes.append(f"Plan exceeds the {after['effective_limit_a']:.1f} A envelope — rejected by the guardrail.")
    elif after["verdict"] == "tight":
        notes.append("Plan lands inside the breaker but eats the safety margin; expect throttling on the next surge.")
    if cap is not None and cap < before["effective_limit_a"] - 0.1:
        notes.append(f"Temporary cap reduces the envelope from {before['effective_limit_a']:.1f} A to {after['effective_limit_a']:.1f} A.")
    if after["phase_imbalance_a"] < before["phase_imbalance_a"] - 1.0:
        notes.append(
            f"Rebalancing cuts neutral current by {before['phase_imbalance_a'] - after['phase_imbalance_a']:.1f} A."
        )
    if bess > before["bess_discharge_a"] + 0.1:
        notes.append(f"BESS discharge frees {bess - before['bess_discharge_a']:.1f} A of feeder headroom.")

    return {
        "verdict": after["verdict"],
        "feasible": after["verdict"] != "violation",
        "scenario": {
            "cap_a": cap,
            "bess_discharge_a": bess,
            "allocation_mode": mode_name,
            "rebalance_phases": bool(options.get("rebalance_phases")),
        },
        "before": before,
        "after": after,
        "delta": {
            "total_a": round(after["total_a"] - before["total_a"], 2),
            "headroom_a": round(after["headroom_a"] - before["headroom_a"], 2),
            "phase_imbalance_a": round(after["phase_imbalance_a"] - before["phase_imbalance_a"], 2),
            "cost_tl_per_hour": round(after["cost_tl_per_hour"] - before["cost_tl_per_hour"], 2),
            "energy_kwh_per_hour": round(after["energy_kwh_per_hour"] - before["energy_kwh_per_hour"], 2),
        },
        "per_evse": per_evse,
        "notes": notes,
    }
