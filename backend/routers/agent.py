"""AI Ops Agent endpoints: autonomy, reasoning, guardrailed actions, what-if, memory, copilot."""

from __future__ import annotations

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.agent_copilot import SUGGESTED_QUESTIONS
from backend.agent_copilot import answer as copilot_answer
from backend.agent_memory import summarise
from backend.ai_agent import AGENT_MODES, FEEDER_HARD_CAP_A, IEC_MAX_A, IEC_MIN_A
from backend.routers.security import get_operator, require_admin, require_api_key
from backend.whatif_engine import simulate

router = APIRouter(dependencies=[Depends(require_api_key)])

class AutonomyRequest(BaseModel):
    mode: str = "shadow"

class ApplyRequest(BaseModel):
    insight_id: str

class FleetCapRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    cap_a: Optional[float] = None

class WhatIfRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    cap_a: Optional[float] = None
    bess_discharge_a: Optional[float] = None
    allocation_mode: Optional[str] = None
    rebalance_phases: bool = False

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=400)
    session_id: str = Field(default="default", max_length=64)
    # Chat may not mutate the grid unless the caller opts in explicitly.
    allow_actions: bool = False

class DismissRequest(BaseModel):
    insight_id: Optional[str] = None

@router.get("/api/agent/status")
def agent_status(request: Request) -> dict:
    core = request.app.state.core
    payload = core.ai_agent.status()
    payload["fleet_cap_a"] = core.agent_cap_a
    payload["site_id"] = core.active_site_id
    payload["feeder_limit_a"] = core.feeder_limit_a
    payload["effective_feeder_limit_a"] = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    payload["managed_total_a"] = round(core.base_load_a, 2)
    payload["headroom_a"] = round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2)
    payload["mqtt_connected"] = bool(core.mqtt and core.mqtt.connected)
    payload["voltage_v"] = round(core.voltage_v, 1)
    payload["transformer_temp_c"] = round(core.transformer_temp_c, 1)
    payload["active_scenario"] = core.active_scenario
    payload["dataset_hour"] = core.dataset_hour
    payload["bess_soc_pct"] = round(core.bess_soc_pct, 1)
    payload["solar_generation_a"] = round(core.solar_generation_a, 2)
    payload["v2g_total_a"] = round(sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"), 2)
    payload["suggested_questions"] = SUGGESTED_QUESTIONS
    return payload

@router.post("/api/agent/run")
def agent_run(request: Request) -> dict:
    core = request.app.state.core
    result = core.ai_agent.run_once(core)
    core.run_control_cycle()
    result["fleet_cap_a"] = core.agent_cap_a
    result["effective_feeder_limit_a"] = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    result["managed_total_a"] = round(core.base_load_a, 2)
    result["headroom_a"] = round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2)
    result["active_scenario"] = core.active_scenario
    result["dataset_hour"] = core.dataset_hour
    result["bess_soc_pct"] = round(core.bess_soc_pct, 1)
    result["solar_generation_a"] = round(core.solar_generation_a, 2)
    result["v2g_total_a"] = round(sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"), 2)
    result["mqtt_connected"] = bool(core.mqtt and core.mqtt.connected)
    result["voltage_v"] = round(core.voltage_v, 1)
    result["transformer_temp_c"] = round(core.transformer_temp_c, 1)
    return result

@router.post("/api/agent/apply")
def agent_apply(request: Request, req: ApplyRequest) -> dict:
    core = request.app.state.core
    operator = get_operator(request)
    result = core.ai_agent.apply(core, req.insight_id, operator=operator)
    if not result.get("applied"):
        raise HTTPException(status_code=400, detail=result.get("reason", "Action rejected by guardrails."))
    core.ai_agent._log_event(  # noqa: SLF001 - single agent instance owns its audit log
        "operator", f"{operator} applied '{result['action']}'."
    )
    result["operator"] = operator
    core.run_control_cycle()
    return result


@router.post("/api/agent/autonomy")
def agent_autonomy(request: Request, req: AutonomyRequest) -> dict:
    core = request.app.state.core
    mode = req.mode.strip().lower() if isinstance(req.mode, str) else ""
    if mode not in AGENT_MODES:
        raise HTTPException(status_code=400, detail=f"mode must be one of {list(AGENT_MODES)}")
    core.ai_agent.set_mode(mode)
    # Remember the operator's choice so a restart keeps the same autonomy.
    if hasattr(core.db, "set_agent_setting"):
        core.db.set_agent_setting("mode", mode)
    core.add_alert("info", "ai-agent", f"Autonomy mode set to '{mode}' by operator.")
    core.run_control_cycle()
    return {"mode": core.ai_agent.mode, "status": "ok"}

@router.post("/api/agent/cap")
def agent_fleet_cap(request: Request, req: FleetCapRequest) -> dict:
    """Manual fleet-cap override (or release with cap_a=null) inside the safety envelope."""
    core = request.app.state.core
    if req.cap_a is None:
        core.agent_cap_a = None
        core.admin_override = False
    else:
        natural = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        numeric_cap = float(req.cap_a) if req.cap_a is not None else None
        if numeric_cap is not None and not math.isfinite(numeric_cap):
            raise HTTPException(status_code=400, detail="cap_a must be finite")
        core.agent_cap_a = round(max(IEC_MIN_A, min(numeric_cap, FEEDER_HARD_CAP_A, natural)), 1)
        core.admin_override = True
        core.add_alert("info", "ai-agent", f"Operator fleet cap set to {core.agent_cap_a:.1f} A (Admin Override).")
    core.persist_agent_override()
    core.run_control_cycle()
    return {"fleet_cap_a": core.agent_cap_a, "admin_override": core.admin_override, "evse_bounds_a": [IEC_MIN_A, IEC_MAX_A], "effective_feeder_limit_a": core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v), "managed_total_a": round(core.base_load_a, 2), "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2), "voltage_v": round(core.voltage_v, 1), "transformer_temp_c": round(core.transformer_temp_c, 1), "bess_soc_pct": round(core.bess_soc_pct, 1), "solar_generation_a": round(core.solar_generation_a, 2), "v2g_total_a": round(sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"), 2), "mqtt_connected": bool(core.mqtt and core.mqtt.connected), "active_scenario": core.active_scenario, "dataset_hour": core.dataset_hour}

@router.post("/api/agent/override")
def agent_admin_override(request: Request, active: bool = True) -> dict:
    """Toggle explicit Admin Override (final say stays with the operator; AI keeps <= 99 A safety)."""
    core = request.app.state.core
    core.admin_override = bool(active)
    if not core.admin_override:
        core.agent_cap_a = None
        core.add_alert("info", "ai-agent", "Admin override released — 100% control returned to AI Autopilot.")
    else:
        core.add_alert("info", "ai-agent", "Admin override active — AI preserves operator decisions.")
    core.persist_agent_override()
    core.run_control_cycle()
    return {"admin_override": core.admin_override, "fleet_cap_a": core.agent_cap_a}

@router.post("/api/agent/whatif")
def agent_whatif(request: Request, req: WhatIfRequest) -> dict:
    """Read-only sandbox: evaluate a plan without mutating live dispatch state."""
    core = request.app.state.core
    options = req.model_dump(exclude_none=True)
    return simulate(core, options)

@router.post("/api/agent/ask")
def agent_ask(request: Request, req: AskRequest) -> dict:
    """Deterministic natural-language copilot over live telemetry and agent insights."""
    core = request.app.state.core
    return copilot_answer(
        core,
        req.question,
        session_id=req.session_id,
        allow_actions=req.allow_actions,
        operator=get_operator(request),
    )

@router.post("/api/agent/dismiss")
def agent_dismiss(request: Request, req: DismissRequest) -> dict:
    """Record an operator dismissal so an ignored recommendation loses confidence."""
    core = request.app.state.core
    operator = get_operator(request)
    insight_id = req.insight_id if isinstance(req.insight_id, str) else (core.ai_agent.insights[0]["id"] if core.ai_agent.insights else "")
    result = core.ai_agent.dismiss(core, insight_id, operator=operator)
    if not result.get("dismissed"):
        raise HTTPException(status_code=400, detail=result.get("reason", "Unknown insight id."))
    result["operator"] = operator
    return result

@router.get("/api/agent/memory")
def agent_memory(request: Request) -> dict:
    core = request.app.state.core
    stats = core.db.agent_outcome_stats()
    payload = summarise(stats)
    payload["recent"] = core.db.list_agent_outcomes(limit=10)
    return payload

@router.delete("/api/agent/memory", dependencies=[Depends(require_admin)])
def agent_memory_clear(request: Request) -> dict:
    core = request.app.state.core
    removed = core.db.clear_agent_outcomes()
    core.ai_agent._log_event("memory", f"Outcome memory cleared ({removed} record(s)).")  # noqa: SLF001
    return {"cleared": True, "removed": removed}

@router.get("/api/agent/log")
def agent_log(request: Request) -> dict:
    core = request.app.state.core
    return {"mode": core.ai_agent.mode, "count": len(core.ai_agent.log), "log": core.ai_agent.log[:25]}

@router.delete("/api/agent/log", dependencies=[Depends(require_admin)])
def agent_log_clear(request: Request) -> dict:
    core = request.app.state.core
    core.ai_agent.log = []
    return {"cleared": True}


@router.get("/api/agent/suggestions")
def agent_suggestions() -> dict:
    """Suggested copilot questions for the operator UI."""
    from backend.agent_copilot import SUGGESTED_QUESTIONS
    return {"suggestions": SUGGESTED_QUESTIONS}


@router.get("/api/agent/insights")
def agent_insights(request: Request) -> dict:
    """Current AI Ops Agent insights and recommendations."""
    core = request.app.state.core
    return {"insights": core.ai_agent.insights or [], "mode": core.ai_agent.mode, "apply_count": core.ai_agent.apply_count, "cap_a": core.agent_cap_a, "feeder_limit_a": core.feeder_limit_a, "effective_feeder_limit_a": core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v), "managed_total_a": round(core.base_load_a, 2), "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2), "bess_soc_pct": round(core.bess_soc_pct, 1), "solar_generation_a": round(core.solar_generation_a, 2), "v2g_total_a": round(sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"), 2), "voltage_v": round(core.voltage_v, 1), "transformer_temp_c": round(core.transformer_temp_c, 1), "mqtt_connected": bool(core.mqtt and core.mqtt.connected), "active_scenario": core.active_scenario, "dataset_hour": core.dataset_hour}


@router.get("/api/agent/capabilities")
def agent_capabilities() -> dict:
    """Advertise the copilot's supported intents and direct commands."""
    return {
        "intents": ["status", "explain", "cost", "safety", "forecast", "evse", "bess", "offline", "plan", "action", "apply", "dismiss", "help"],
        "commands": ["apply_plan", "autopilot_on", "autopilot_off"],
        "endpoints": ["/api/agent/ask", "/api/agent/status", "/api/agent/run", "/api/agent/apply", "/api/agent/autonomy", "/api/agent/cap", "/api/agent/whatif", "/api/agent/insights", "/api/agent/suggestions", "/api/agent/memory", "/api/agent/log"],
    }
