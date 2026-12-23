"""Mirror simulator control actions onto in-process control-core state.

The virtual edge communicates over MQTT in production, but REST/OCPP handlers, scenario
triggers, and tests also run without a live broker. Applying each action locally keeps the
authoritative state consistent regardless of whether the MQTT simulator is connected.
"""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, Any

from shared.models import EVSEStatus

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState


def _clamp(value: Any, low: float, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return max(low, min(high, number))


def apply_sim_action(core: "ControlCoreState", action: dict[str, Any]) -> None:
    """Apply one simulator action's state effect to ``core`` (idempotent, never raises)."""
    if not isinstance(action, dict):
        return
    kind = str(action.get("type") or action.get("action") or "")
    if kind == "set_base_load":
        base = _clamp(action.get("base_load_a"), 0.0, 200.0)
        if base is not None:
            core.base_load_a = round(base, 1)
        return
    if kind == "set_sim_speed":
        if action.get("speed_multiplier") is not None:
            speed = _clamp(action.get("speed_multiplier"), 0.5, 10.0)
            if speed is not None:
                core.sim_speed_multiplier = round(speed, 2)
        if "paused" in action:
            core.sim_paused = bool(action.get("paused"))

    evse_id = str(action.get("evse_id") or "")
    evse = core.evses.get(evse_id)
    if evse is None:
        return

    if kind == "plug":
        evse.connected_vehicle = True
        soc = _clamp(action.get("soc_pct"), 5.0, 95.0) if action.get("soc_pct") is not None else None
        if soc is not None:
            evse.soc_pct = round(soc, 1)
        if evse.status == EVSEStatus.IDLE:
            evse.status = EVSEStatus.CHARGING
    elif kind in ("unplug", "unlock"):
        evse.connected_vehicle = False
        if evse.status in (EVSEStatus.CHARGING, EVSEStatus.PAUSED_BY_LB, EVSEStatus.FULL):
            evse.status = EVSEStatus.IDLE
        evse.current_a = 0.0
        evse.power_kw = 0.0
    elif kind == "disconnect":
        evse.status = EVSEStatus.OFFLINE
        evse.current_a = 0.0
        evse.power_kw = 0.0
        core.offline_detected_at.setdefault(evse_id, time.monotonic())
    elif kind == "reconnect":
        evse.status = EVSEStatus.CHARGING if evse.connected_vehicle else EVSEStatus.IDLE
        core.last_seen[evse_id] = time.monotonic()
        core.offline_detected_at.pop(evse_id, None)
    elif kind == "fault":
        evse.status = EVSEStatus.OFFLINE
        evse.current_a = 0.0
        evse.power_kw = 0.0
        core.offline_detected_at.setdefault(evse_id, time.monotonic())
    elif kind == "clear_fault":
        evse.status = EVSEStatus.CHARGING if evse.connected_vehicle else EVSEStatus.IDLE
        core.last_seen[evse_id] = time.monotonic()
        core.offline_detected_at.pop(evse_id, None)
    elif kind == "set_phase":
        phases = action.get("phases")
        if phases in (1, 3):
            evse.phases = int(phases)
        phase = action.get("assigned_phase")
        if phase in ("L1", "L2", "L3"):
            evse.assigned_phase = phase
    elif kind == "set_priority":
        priority = _clamp(action.get("priority"), 1, 5)
        if priority is not None:
            evse.priority = int(priority)
    elif kind == "set_v2g":
        enabled = bool(action.get("v2g_enabled", action.get("enabled", False)))
        if enabled:
            raw = action.get("v2g_discharge_a", action.get("amps", 10.0))
            amps = _clamp(raw, 0.0, 16.0)
            evse.v2g_enabled = True
            evse.v2g_discharge_a = round(amps if amps is not None else 10.0, 1)
        else:
            evse.v2g_enabled = False
            evse.v2g_discharge_a = 0.0
    elif kind == "set_schedule":
        dep = _clamp(action.get("departure_minutes"), 5, 1440)
        if dep is not None:
            evse.departure_minutes = int(dep)
        target = _clamp(action.get("target_soc_pct"), 10.0, 100.0)
        if target is not None:
            evse.target_soc_pct = round(target, 1)
    elif kind == "set_soc":
        soc = _clamp(action.get("soc_pct"), 0.0, 100.0)
        if soc is not None:
            evse.soc_pct = round(soc, 1)
