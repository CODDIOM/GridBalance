"""Guardrailed action executor for the AI Ops Agent.

Every mutation passes through this module so the agent can never leave the electrical safety
envelope: per-EVSE ``6 A - 32 A`` (IEC 61851-1), ``<= 99 A`` feeder cap, and a whitelist of
permitted action kinds.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from backend.agent_rules import BESS_MAX_DISCHARGE_A, FEEDER_HARD_CAP_A, IEC_MAX_A, IEC_MIN_A, clamp
from shared.models import AllocationMode, EVSEStatus

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState


def apply_plan_to_core(
    core: "ControlCoreState",
    plan: dict[str, Any],
    *,
    operator: str = "operator",
    trigger_cycle: bool = True,
) -> dict[str, Any]:
    """Apply an AI forecast schedule's windows, priorities, and OCPP profile caps safely."""
    planned_evs = plan.get("evses", [])
    if not planned_evs:
        return {
            "applied": False,
            "reason": "No plugged EVs require charging.",
            "evses_updated": [],
            "summary": plan.get("summary") or {},
        }

    updated: list[dict[str, Any]] = []
    for item in planned_evs:
        if not isinstance(item, dict):
            continue
        ev_id = item.get("evse_id")
        if ev_id not in core.evses:
            continue
        ev = core.evses[ev_id]
        try:
            dep_min = max(5, min(1440, int(item["departure_minutes"])))
            now_a = float(item["now_current_a"])
        except (TypeError, ValueError, KeyError):
            continue
        prio = 3 if now_a >= 16.0 else (2 if now_a >= IEC_MIN_A else 1)
        safe_cap_a = round(clamp(now_a if now_a >= IEC_MIN_A else IEC_MIN_A, IEC_MIN_A, IEC_MAX_A), 1)

        ev.departure_minutes = dep_min
        ev.priority = prio
        core._send_sim_action(
            {"type": "set_schedule", "evse_id": ev_id, "departure_minutes": dep_min, "target_soc_pct": ev.target_soc_pct}
        )
        core._send_sim_action({"type": "set_priority", "evse_id": ev_id, "priority": prio})
        ocpp_cmd = {
            "action": "SetChargingProfile",
            "stackLevel": 2,
            "chargingRateUnit": "A",
            "limit": safe_cap_a,
            "source": "ai-planner",
        }
        core.last_commands[ev_id] = ocpp_cmd
        core.log_ocpp(ev_id, "SetChargingProfile", ocpp_cmd)
        updated.append(
            {
                "evse_id": ev_id,
                "departure_minutes": dep_min,
                "priority": prio,
                "slot0_cap_a": safe_cap_a,
                "deferred": now_a < IEC_MIN_A,
            }
        )

    if trigger_cycle:
        core.run_control_cycle()
    try:
        savings = float((plan.get("summary") or {}).get("savings_tl", 0.0))
    except (TypeError, ValueError):
        savings = 0.0
    core.add_alert(
        "info",
        "ai-planner",
        f"AI schedule applied to {len(updated)} EVSE(s) by {operator} (est. savings {savings:.2f} TL).",
        operator=operator,
    )
    return {
        "applied": True,
        "operator": operator,
        "evses_updated": updated,
        "summary": plan.get("summary") or {},
    }


def apply_action(core: "ControlCoreState", action: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    """Execute one whitelisted action, clamped to safety bounds. Returns (applied, reason, detail)."""
    if not isinstance(action, dict):
        return False, "Invalid action payload.", {}
    kind = str(action.get("kind", ""))
    params = action.get("params")
    if not isinstance(params, dict):
        params = {}
    detail: dict[str, Any] = {}

    if kind == "set_fleet_cap":
        try:
            requested = float(params.get("cap_a", FEEDER_HARD_CAP_A))
        except (TypeError, ValueError):
            return False, "Invalid fleet cap value.", {}
        natural_limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        ceiling = min(FEEDER_HARD_CAP_A, natural_limit)
        cap = round(clamp(requested, IEC_MIN_A, ceiling), 1)
        core.agent_cap_a = cap
        detail = {"fleet_cap_a": cap}

    elif kind == "clear_fleet_cap":
        core.agent_cap_a = None
        detail = {"fleet_cap_a": None}

    elif kind == "set_bess_discharge":
        if core.bess_soc_pct <= 15.0:
            return False, "BESS SoC below 15% — discharge blocked by guardrail.", {}
        try:
            amps = clamp(float(params.get("amps", 15.0)), 0.0, BESS_MAX_DISCHARGE_A)
        except (TypeError, ValueError):
            return False, "Invalid BESS discharge value.", {}
        core.bess_discharge_a = round(amps, 1)
        detail = {"bess_discharge_a": core.bess_discharge_a}

    elif kind in ("enable_auto_bess", "enable_auto_thermal"):
        enabled = bool(params.get("enabled", True))
        if kind == "enable_auto_bess":
            core.auto_bess_enabled = enabled
        else:
            core.auto_thermal_enabled = enabled
        detail = {kind: enabled}

    elif kind == "rebalance_phases":
        phases = ("L1", "L2", "L3")
        idx = 0
        moved: dict[str, str] = {}
        for evse_id in sorted(core.evses):
            evse = core.evses[evse_id]
            if evse.phases == 1:
                evse.assigned_phase = phases[idx % 3]  # type: ignore[assignment]
                moved[evse_id] = str(evse.assigned_phase)
                idx += 1
        detail = {"reassigned": moved}

    elif kind == "set_mode":
        mode = str(params.get("mode", "soc_priority"))
        if mode not in ("equal", "soc_priority"):
            return False, f"Unsupported allocation mode '{mode}'.", {}
        core.allocation_mode = AllocationMode(mode)
        detail = {"allocation_mode": mode}

    elif kind == "reset_evse":
        evse_id = str(params.get("evse_id", ""))
        if evse_id not in core.evses:
            return False, f"Unknown EVSE '{evse_id}'.", {}
        core.last_seen[evse_id] = time.monotonic()
        core.offline_detected_at.pop(evse_id, None)
        evse = core.evses[evse_id]
        evse.status = EVSEStatus.CHARGING if evse.connected_vehicle else EVSEStatus.IDLE
        # Tell the virtual edge too: clear a latched fault and bring a dropped MQTT link back.
        core._send_sim_action({"type": "clear_fault", "evse_id": evse_id})
        core._send_sim_action({"type": "reconnect", "evse_id": evse_id})
        core.log_ocpp(evse_id, "Reset", {"type": "Soft", "protocol": "OCPP 1.6J", "healed_by": "ai-agent"})
        core.add_alert("info", "ai-agent", f"AI Auto-Healed {evse_id}: OCPP Soft Reset recovered link & cleared fault.")
        detail = {"evse_id": evse_id, "reset": "Soft"}

    elif kind == "set_v2g":
        evse_id = str(params.get("evse_id", ""))
        if evse_id not in core.evses:
            return False, f"Unknown EVSE '{evse_id}'.", {}
        ev = core.evses[evse_id]
        enabled = bool(params.get("enabled", False))
        if enabled and ev.soc_pct <= 25.0:
            return False, "EV SoC <= 25% — V2G discharge blocked by battery protection floor.", {}
        if enabled:
            try:
                amps = round(clamp(float(params.get("amps", 10.0)), 0.0, 16.0), 1)
            except (TypeError, ValueError):
                return False, "Invalid V2G discharge value.", {}
        else:
            amps = 0.0
        ev.v2g_enabled = enabled
        ev.v2g_discharge_a = amps
        core._send_sim_action({"type": "set_v2g", "evse_id": evse_id, "v2g_enabled": enabled, "v2g_discharge_a": amps})
        core.log_ocpp(evse_id, "DataTransfer", {"vendorId": "GridBalance", "messageId": "V2GDispatch", "enabled": enabled, "amps": amps})
        detail = {"evse_id": evse_id, "v2g_enabled": enabled, "v2g_discharge_a": amps}

    elif kind == "apply_ai_schedule":
        plan = params.get("plan")
        if not isinstance(plan, dict):
            return False, "Invalid AI schedule payload.", {}
        res = apply_plan_to_core(core, plan, operator="ai-agent", trigger_cycle=False)
        if not res.get("applied"):
            return False, str(res.get("reason") or "No plugged EVs require charging."), {}
        detail = {"evses_updated": len(res["evses_updated"]), "savings_tl": res["summary"].get("savings_tl", 0.0)}

    else:
        return False, f"Action '{kind}' is not in the agent whitelist.", {}

    # Hard invariant: whatever happened above, no EVSE may hold a cap outside IEC 61851-1.
    for evse in core.evses.values():
        evse.allocated_limit_a = round(clamp(evse.allocated_limit_a, IEC_MIN_A, IEC_MAX_A), 1)

    return True, "", detail
