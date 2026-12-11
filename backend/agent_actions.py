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


def apply_action(core: "ControlCoreState", action: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    """Execute one whitelisted action, clamped to safety bounds. Returns (applied, reason, detail)."""
    kind = str(action.get("kind", ""))
    params = action.get("params") or {}
    detail: dict[str, Any] = {}

    if kind == "set_fleet_cap":
        requested = float(params.get("cap_a", FEEDER_HARD_CAP_A))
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
        amps = clamp(float(params.get("amps", 15.0)), 0.0, BESS_MAX_DISCHARGE_A)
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
        core.log_ocpp(evse_id, "Reset", {"type": "Soft", "protocol": "OCPP 1.6J"})
        detail = {"evse_id": evse_id, "reset": "Soft"}

    else:
        return False, f"Action '{kind}' is not in the agent whitelist.", {}

    # Hard invariant: whatever happened above, no EVSE may hold a cap outside IEC 61851-1.
    for evse in core.evses.values():
        evse.allocated_limit_a = round(clamp(evse.allocated_limit_a, IEC_MIN_A, IEC_MAX_A), 1)

    return True, "", detail
