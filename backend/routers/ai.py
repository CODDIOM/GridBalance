"""AI endpoints: ML base-load forecast, predictive charging plan, and the model card."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Query, Request

from backend.ml_forecaster import load_model
from backend.smart_planner import build_plan, window_minutes

router = APIRouter()


def _now_hour(core: Any, hour: Optional[float]) -> float:
    if hour is not None:
        return float(hour) % 24.0
    ds = getattr(core, "dataset_hour", None)
    if ds and ":" in ds:
        hh, mm = ds.split(":")[:2]
        return int(hh) + int(mm) / 60.0
    now = datetime.now()
    return now.hour + now.minute / 60.0


def _plan(
    request: Request, hour: Optional[float], evses_override: Optional[list[dict]] = None, window: Optional[str] = None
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
    )


@router.get("/api/ai/model")
def get_ai_model() -> dict:
    m = load_model()
    return {k: v for k, v in m.items() if k != "weights"} | {"n_weights": len(m["weights"])}


@router.get("/api/ai/forecast")
def get_ai_forecast(request: Request, hour: Optional[float] = Query(default=None, ge=0.0, le=24.0)) -> dict:
    plan = _plan(request, hour, evses_override=[])
    return {"model": plan["model"], "now_hour": plan["now_hour"], "slot_minutes": plan["slot_minutes"], "slots": plan["slots"]}


@router.get("/api/ai/plan")
def get_ai_plan(
    request: Request,
    hour: Optional[float] = Query(default=None, ge=0.0, le=24.0),
    window: Optional[str] = Query(default=None, pattern=r"^(asis|overnight|\d{1,2}(\.\d)?)$"),
) -> dict:
    """window = what-if parking time: 'asis' (default), 'overnight' (until 07:00) or hours such as '12'."""
    return _plan(request, hour, window=window)
