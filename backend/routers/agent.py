"""AI Ops Agent endpoints: autonomy control, reasoning cycles, action applying, audit log."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.ai_agent import AGENT_MODES, FEEDER_HARD_CAP_A, IEC_MAX_A, IEC_MIN_A
from backend.routers.security import get_operator, require_admin, require_api_key

router = APIRouter(dependencies=[Depends(require_api_key)])


class AutonomyRequest(BaseModel):
    mode: str = "shadow"


class ApplyRequest(BaseModel):
    insight_id: str


class FleetCapRequest(BaseModel):
    cap_a: Optional[float] = None


@router.get("/api/agent/status")
def agent_status(request: Request) -> dict:
    core = request.app.state.core
    payload = core.ai_agent.status()
    payload["fleet_cap_a"] = core.agent_cap_a
    payload["site_id"] = core.active_site_id
    return payload


@router.post("/api/agent/run")
def agent_run(request: Request) -> dict:
    core = request.app.state.core
    result = core.ai_agent.run_once(core)
    core.run_control_cycle()
    result["fleet_cap_a"] = core.agent_cap_a
    return result


@router.post("/api/agent/apply")
def agent_apply(request: Request, req: ApplyRequest) -> dict:
    core = request.app.state.core
    result = core.ai_agent.apply(core, req.insight_id)
    if not result.get("applied"):
        raise HTTPException(status_code=400, detail=result.get("reason", "Action rejected by guardrails."))
    operator = get_operator(request)
    core.ai_agent._log_event(  # noqa: SLF001 - single agent instance owns its audit log
        "operator", f"{operator} applied '{result['action']}'."
    )
    result["operator"] = operator
    return result


@router.post("/api/agent/autonomy")
def agent_autonomy(request: Request, req: AutonomyRequest) -> dict:
    core = request.app.state.core
    mode = req.mode.strip().lower()
    if mode not in AGENT_MODES:
        raise HTTPException(status_code=400, detail=f"mode must be one of {list(AGENT_MODES)}")
    core.ai_agent.set_mode(mode)
    core.add_alert("info", "ai-agent", f"Autonomy mode set to '{mode}' by operator.")
    core.run_control_cycle()
    return {"mode": core.ai_agent.mode, "status": "ok"}


@router.post("/api/agent/cap")
def agent_fleet_cap(request: Request, req: FleetCapRequest) -> dict:
    """Manual fleet-cap override (or release with cap_a=null) inside the safety envelope."""
    core = request.app.state.core
    if req.cap_a is None:
        core.agent_cap_a = None
    else:
        natural = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        core.agent_cap_a = round(max(IEC_MIN_A, min(float(req.cap_a), FEEDER_HARD_CAP_A, natural)), 1)
        core.add_alert("info", "ai-agent", f"Operator fleet cap set to {core.agent_cap_a:.1f} A.")
    core.run_control_cycle()
    return {"fleet_cap_a": core.agent_cap_a, "evse_bounds_a": [IEC_MIN_A, IEC_MAX_A]}


@router.get("/api/agent/log")
def agent_log(request: Request) -> dict:
    core = request.app.state.core
    return {"mode": core.ai_agent.mode, "count": len(core.ai_agent.log), "log": core.ai_agent.log[:25]}


@router.delete("/api/agent/log", dependencies=[Depends(require_admin)])
def agent_log_clear(request: Request) -> dict:
    core = request.app.state.core
    core.ai_agent.log = []
    return {"cleared": True}
