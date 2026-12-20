"""Autonomous V2G peak-shaving & departure release helper for Autopilot mode."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from backend.agent_actions import apply_action
from shared.models import EVSEStatus

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.ai_agent import AIOpsAgent
    from backend.control_core import ControlCoreState


def maybe_auto_v2g(agent: "AIOpsAgent", core: "ControlCoreState", now: float, cooldown_s: float) -> Optional[dict[str, Any]]:
    """Engage temporary 10 A V2G peak-shaving from high-SoC parked EVs, or release before departure."""
    tier, _ = core._tou_tariff()

    # 1. Release V2G safely once off-peak arrives, base load subsides, SoC drops <= 35%, or departure <= 90m.
    for ev in core.evses.values():
        if not (ev.v2g_enabled and ev.v2g_discharge_a > 0):
            continue
        if tier == "off_peak" or core.base_load_a < 45.0 or ev.soc_pct <= 35.0 or ev.departure_minutes <= 90:
            last = agent._auto_applied_at.get(f"auto:v2g_rel:{ev.evse_id}")
            if last is not None and now - last < cooldown_s:
                continue
            action: dict[str, Any] = {
                "kind": "set_v2g",
                "label": f"Release V2G on {ev.evse_id} for recharge",
                "params": {"evse_id": ev.evse_id, "enabled": False, "amps": 0.0},
            }
            before = agent._feeder_metrics(core)
            ok, _, detail = apply_action(core, action)
            if ok:
                agent._auto_applied_at[f"auto:v2g_rel:{ev.evse_id}"] = now
                agent.apply_count += 1
                agent._log_event("action", str(action["label"]), insight_id="R13-v2g-release", detail=detail)
                after = agent._feeder_metrics(core)
                agent._record_outcome(core, {"id": "R13-v2g-release", "severity": "info", "confidence": 0.85, "action": action}, before, after, "ai-agent")
                return {"applied": True, "insight_id": "R13-v2g-release", "action": action["label"], "detail": detail}

    # 2. Discharge 10 A temporarily when peak tariff or tight feeder headroom hits and a donor EV (>= 65% SoC, >= 180m) exists.
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    v2g_total = sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE)
    net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g_total)
    headroom = max(0.0, eff - core.safety_margin_a - net_base)
    if not (tier == "peak" or (core.base_load_a >= 65.0 and headroom < 24.0)):
        return None
    last_shave = agent._auto_applied_at.get("auto:v2g_shave")
    if last_shave is not None and now - last_shave < cooldown_s:
        return None
    if any(e.v2g_enabled and e.v2g_discharge_a > 0 for e in core.evses.values()):
        return None

    donors = [
        e for e in core.evses.values()
        if e.connected_vehicle and e.status != EVSEStatus.OFFLINE and not e.v2g_enabled and e.soc_pct >= 65.0 and e.departure_minutes >= 180
    ]
    if not donors:
        return None
    donor = max(donors, key=lambda e: e.soc_pct)
    action = {
        "kind": "set_v2g",
        "label": f"Peak-shave 10 A V2G via {donor.evse_id} ({donor.soc_pct:.0f}% SoC)",
        "params": {"evse_id": donor.evse_id, "enabled": True, "amps": 10.0},
    }
    before = agent._feeder_metrics(core)
    ok, _, detail = apply_action(core, action)
    if not ok:
        return None
    agent._auto_applied_at["auto:v2g_shave"] = now
    agent.apply_count += 1
    core.add_alert("info", "ai-agent", f"Autonomous V2G active: {donor.evse_id} discharging 10 A during peak.")
    agent._log_event("action", str(action["label"]), insight_id="R13-v2g-peak-shave", detail=detail)
    after = agent._feeder_metrics(core)
    agent._record_outcome(core, {"id": "R13-v2g-peak-shave", "severity": "warning", "confidence": 0.85, "action": action}, before, after, "ai-agent")
    return {"applied": True, "insight_id": "R13-v2g-peak-shave", "action": action["label"], "detail": detail}
