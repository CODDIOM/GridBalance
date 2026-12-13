"""AI endpoints: ML base-load forecast, predictive charging plan, and the model card."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request

from backend.ml_forecaster import load_model
from backend.routers.security import get_operator, require_api_key
from backend.smart_planner import MAX_A, MIN_A, build_plan, current_hour, window_minutes

router = APIRouter()


def _now_hour(core: Any, hour: Optional[float]) -> float:
    return float(hour) % 24.0 if hour is not None else current_hour(core)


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


@router.post("/api/ai/apply", dependencies=[Depends(require_api_key)])
def apply_ai_plan(
    request: Request,
    hour: Optional[float] = Query(default=None, ge=0.0, le=24.0),
    window: Optional[str] = Query(default=None, pattern=r"^(asis|overnight|\d{1,2}(\.\d)?)$"),
) -> dict:
    """Apply the AI forecast schedule's departure windows, priorities, and OCPP profile caps safely."""
    core = request.app.state.core
    operator = get_operator(request)
    plan = _plan(request, hour, window=window)
    planned_evs = plan.get("evses", [])
    if not planned_evs:
        return {
            "applied": False,
            "reason": "No plugged EVs require charging.",
            "evses_updated": [],
            "summary": plan["summary"],
        }

    updated: list[dict[str, Any]] = []
    for item in planned_evs:
        ev_id = item["evse_id"]
        if ev_id not in core.evses:
            continue
        ev = core.evses[ev_id]
        dep_min = max(5, min(1440, int(item["departure_minutes"])))
        now_a = float(item["now_current_a"])
        prio = 3 if now_a >= 16.0 else (2 if now_a >= MIN_A else 1)
        safe_cap_a = round(max(MIN_A, min(MAX_A, now_a if now_a >= MIN_A else MIN_A)), 1)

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
                "deferred": now_a < MIN_A,
            }
        )

    core.run_control_cycle()
    savings = float(plan["summary"].get("savings_tl", 0.0))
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
        "summary": plan["summary"],
    }
