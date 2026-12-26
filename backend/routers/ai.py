"""AI endpoints: ML base-load forecast, predictive charging plan, and the model card."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request

from backend.agent_actions import apply_plan_to_core
from backend.ml_forecaster import load_model
from backend.routers.security import get_operator, require_api_key
from backend.smart_planner import build_plan, current_hour, window_minutes

router = APIRouter()


def _now_hour(core: Any, hour: Optional[float]) -> float:
    return float(hour) % 24.0 if hour is not None else current_hour(core)


def _plan(
    request: Request,
    hour: Optional[float],
    evses_override: Optional[list[dict]] = None,
    window: Optional[str] = None,
    objective: str = "cost",
) -> dict:
    core = request.app.state.core
    evses = evses_override
    if evses is None:
        evses = [e.model_dump(mode="json") for e in core.evses.values()]
    now_hour = _now_hour(core, hour)
    override = window_minutes(window, now_hour)
    if override is not None:
        evses = [{**e, "departure_minutes": override} for e in evses]
    limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    return build_plan(
        evses=evses,
        now_hour=now_hour,
        current_gross_a=core.base_load_a,
        feeder_limit_a=limit,
        margin_a=core.safety_margin_a,
        tariffs=core.tariff_rates,
        spot_price=core.spot_price_override_tl,
        voltage_v=core.voltage_v,
        objective=objective,
    )


@router.get("/api/ai/model")
def get_ai_model() -> dict:
    m = load_model()
    weights = m.get("weights", []) if isinstance(m, dict) else []
    return {k: v for k, v in (m.items() if isinstance(m, dict) else []) if k != "weights"} | {"n_weights": len(weights)}


@router.get("/api/ai/forecast")
def get_ai_forecast(request: Request, hour: Optional[float] = Query(default=None, ge=0.0, le=24.0)) -> dict:
    plan = _plan(request, hour, evses_override=[])
    return {
        "model": plan.get("model"),
        "now_hour": plan.get("now_hour"),
        "slot_minutes": plan.get("slot_minutes"),
        "slots": plan.get("slots", []),
    }


@router.get("/api/ai/plan")
def get_ai_plan(
    request: Request,
    hour: Optional[float] = Query(default=None, ge=0.0, le=24.0),
    window: Optional[str] = Query(default=None, pattern=r"^(asis|overnight|\d{1,2}(\.\d)?)$"),
    objective: str = Query(default="cost", pattern=r"^(cost|carbon|balanced)$"),
) -> dict:
    """window = what-if parking time; objective = cost (default), carbon or balanced trade-off."""
    return _plan(request, hour, window=window, objective=objective)


@router.post("/api/ai/apply", dependencies=[Depends(require_api_key)])
def apply_ai_plan(
    request: Request,
    hour: Optional[float] = Query(default=None, ge=0.0, le=24.0),
    window: Optional[str] = Query(default=None, pattern=r"^(asis|overnight|\d{1,2}(\.\d)?)$"),
    objective: str = Query(default="cost", pattern=r"^(cost|carbon|balanced)$"),
) -> dict:
    """Apply the AI forecast schedule's departure windows, priorities, and OCPP profile caps safely."""
    core = request.app.state.core
    operator = get_operator(request)
    plan = _plan(request, hour, window=window, objective=objective)
    return apply_plan_to_core(core, plan, operator=operator, trigger_cycle=True)
