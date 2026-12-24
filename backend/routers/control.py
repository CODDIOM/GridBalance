"""Operator control, scenario, DER (Solar/BESS), and EVSE action endpoints."""

from __future__ import annotations

import math
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from backend.routers.security import get_operator, require_api_key
from shared.models import AllocationMode

router = APIRouter(dependencies=[Depends(require_api_key)])

class ModeRequest(BaseModel):
    mode: AllocationMode

class ScenarioRequest(BaseModel):
    scenario: str

class SpotTariffRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    spot_price_tl: Optional[float] = None

class DeratingRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    transformer_temp_c: float

class SolarRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    solar_generation_a: float

class BessRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    bess_discharge_a: float
    bess_soc_pct: Optional[float] = None

class SimSpeedRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    speed_multiplier: float = 1.0
    paused: bool = False

@router.post("/api/derating")
def set_derating(request: Request, req: DeratingRequest) -> dict:
    core = request.app.state.core
    core.transformer_temp_c = round(max(20.0, min(105.0, req.transformer_temp_c)), 1)
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
    if core.transformer_temp_c > 65.0:
        core.add_alert(
            "warning",
            "thermal-guard",
            f"Transformer at {core.transformer_temp_c:.1f}°C — thermal derating active (limit {eff:.1f} A).",
        )
    else:
        core.add_alert(
            "info",
            "thermal-guard",
            f"Transformer at {core.transformer_temp_c:.1f}°C — nominal {eff:.1f} A limit restored.",
        )
    core.run_control_cycle()
    return {"transformer_temp_c": core.transformer_temp_c, "effective_feeder_limit_a": eff}

@router.post("/api/solar")
def set_solar(request: Request, req: SolarRequest) -> dict:
    core = request.app.state.core
    core.solar_generation_a = round(max(0.0, min(40.0, req.solar_generation_a)), 1)
    core.add_alert("info", "solar-pv", f"Solar PV self-consumption offset set to {core.solar_generation_a:.1f} A.")
    core.run_control_cycle()
    return {"solar_generation_a": core.solar_generation_a}

@router.post("/api/bess")
def set_bess(request: Request, req: BessRequest) -> dict:
    core = request.app.state.core
    core.bess_discharge_a = round(max(0.0, min(20.0, req.bess_discharge_a)), 1)
    if req.bess_soc_pct is not None:
        core.bess_soc_pct = round(max(0.0, min(100.0, req.bess_soc_pct)), 1)
    core.add_alert(
        "info",
        "bess",
        f"Stationary BESS discharging {core.bess_discharge_a:.1f} A (SoC {core.bess_soc_pct:.1f}%).",
    )
    core.run_control_cycle()
    return {"bess_discharge_a": core.bess_discharge_a, "bess_soc_pct": core.bess_soc_pct}

@router.post("/api/mode")
def set_mode(request: Request, req: ModeRequest) -> dict:
    core = request.app.state.core
    core.allocation_mode = req.mode if req.mode in (AllocationMode.EQUAL, AllocationMode.SOC_PRIORITY) else core.allocation_mode
    core.add_alert("info", "operator", f"Allocation mode switched to {req.mode.value.upper()}.")
    core.run_control_cycle()
    return {"allocation_mode": core.allocation_mode}

@router.post("/api/scenario")
def trigger_scenario(request: Request, req: ScenarioRequest) -> dict:
    core = request.app.state.core
    sc = (req.scenario or "").strip()
    if not sc:
        raise HTTPException(status_code=400, detail="scenario is required")
    core.active_scenario = sc
    core.scenario_started_at = time.monotonic()
    core.stress_stage = -1

    if sc == "off_peak_night":
        core._send_sim_action({"type": "set_base_load", "base_load_a": 20.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-1", "soc_pct": 25.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-2", "soc_pct": 40.0})
        core._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
        core._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        core.add_alert("info", "scenario", "Off-Peak Night activated: 20 A base, 2 EVs @ full 32 A (84 A total).")
    elif sc == "daytime_peak":
        core._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-1", "soc_pct": 30.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-2", "soc_pct": 45.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-3", "soc_pct": 60.0})
        core._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        core.add_alert("info", "scenario", "Campus Daytime Peak activated: 45 A base, 3 EVs (Unmanaged = 141 A Trip).")
    elif sc == "hvac_surge":
        core._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-1", "soc_pct": 30.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-2", "soc_pct": 50.0})
        core._send_sim_action({"type": "plug", "evse_id": "evse-3", "soc_pct": 70.0})
        core._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        core.add_alert("critical", "scenario", "Peak + HVAC Surge activated: 60 A base, 3 EVs (13 A safe throttle).")
    elif sc == "floor_6a_test":
        core._send_sim_action({"type": "set_base_load", "base_load_a": 80.0})
        for i, soc in [(1, 20.0), (2, 45.0), (3, 70.0), (4, 88.0)]:
            core._send_sim_action({"type": "plug", "evse_id": f"evse-{i}", "soc_pct": soc})
        core.add_alert("warning", "scenario", "6 A IEC Floor Test: 80 A base + 4 EVs -> highest-SoC EVSE paused.")
    elif sc == "stress_test_60s":
        core.add_alert("info", "stress-test", "Started 60-Second Stress Test (Zero Breaker Trips proof).")
    elif sc == "daily_24h_cycle":
        core.add_alert("info", "daily-cycle", "Started 24-Hour Accelerated Daily Cycle (Night -> Solar Midday -> Evening Peak).")
    elif sc == "real_data_replay":
        count = core.load_default_dataset()
        core.add_alert("info", "dataset", f"Replaying Istanbul Campus 24h real meter dataset ({count} intervals).")

    core.run_control_cycle()
    return {"scenario": sc}

@router.post("/api/sim/speed")
def set_sim_speed(request: Request, req: SimSpeedRequest) -> dict:
    core = request.app.state.core
    core.sim_speed_multiplier = round(max(0.5, min(10.0, req.speed_multiplier)), 1)
    core.sim_paused = req.paused
    core._send_sim_action(
        {
            "type": "set_sim_speed",
            "speed_multiplier": core.sim_speed_multiplier,
            "paused": core.sim_paused,
        }
    )
    core.add_alert(
        "info",
        "simulator",
        f"Simulation speed set to {core.sim_speed_multiplier:.1f}x ({'paused' if core.sim_paused else 'running'}).",
    )
    return {"speed_multiplier": core.sim_speed_multiplier, "paused": core.sim_paused}

@router.post("/api/tariff/spot")
def set_spot_tariff(request: Request, req: SpotTariffRequest) -> dict:
    core = request.app.state.core
    if req.spot_price_tl is None:
        core.spot_price_override_tl = None
        core.add_alert("info", "tariff", "Restored automatic ToU tariff schedule.", operator=get_operator(request))
    else:
        core.spot_price_override_tl = round(max(0.1, min(25.0, req.spot_price_tl)), 2)
        core.add_alert(
            "info",
            "tariff",
            f"Dynamic spot tariff active: {core.spot_price_override_tl:.2f} TL/kWh.",
            operator=get_operator(request),
        )
    tier, rate = core._tou_tariff()
    core.run_control_cycle()
    return {"tariff_tier": tier, "tariff_rate_per_kwh": rate}

class BaseLoadRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    base_load_a: float

@router.post("/api/sim/base-load", dependencies=[Depends(require_api_key)])
def set_base_load(request: Request, req: BaseLoadRequest) -> dict:
    core = request.app.state.core
    val = round(max(5.0, min(95.0, req.base_load_a)), 1)
    core.base_load_a = val
    core._send_sim_action({"type": "set_base_load", "base_load_a": val})
    core.add_alert("info", "operator", f"Building base load adjusted to {val:.1f} A.", operator=get_operator(request))
    core.run_control_cycle()
    return {"base_load_a": val}

@router.post("/api/reset-demo", dependencies=[Depends(require_api_key)])
def reset_demo(request: Request) -> dict:
    core = request.app.state.core
    core.alerts.clear()
    core.kpis = type(core.kpis)()
    core.total_energy_kwh = 0.0
    core.estimated_cost_saved_tl = 0.0
    core.peak_shaved_a = 0.0
    core.spot_price_override_tl = None
    core.solar_generation_a = 0.0
    core.bess_discharge_a = 0.0
    core.transformer_temp_c = 45.0
    core.agent_cap_a = None
    core.admin_override = False
    for evse in core.evses.values():
        evse.manual_cap_a = None
    core.persist_agent_override()
    core.ai_agent.log = []
    core.add_alert("info", "operator", "Demo KPIs, DER offsets, and alert feed reset.", operator=get_operator(request))
    core.run_control_cycle()
    return {"status": "reset"}

class DatasetReplayRequest(BaseModel):
    samples: list[dict]

@router.post("/api/dataset/replay", dependencies=[Depends(require_api_key)])
def replay_custom_dataset(request: Request, req: DatasetReplayRequest) -> dict:
    core = request.app.state.core
    samples: list[dict] = []
    for raw in req.samples or []:
        if not isinstance(raw, dict):
            continue
        try:
            base_a = float(raw.get("base_load_a", 45.0))
            solar_a = float(raw.get("solar_a", 0.0))
            evs_connected = int(raw.get("evs_connected", 3))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(base_a) and math.isfinite(solar_a)):
            continue
        entry = dict(raw)
        entry.update(
            base_load_a=round(max(0.0, min(90.0, base_a)), 1),
            solar_a=round(max(0.0, min(40.0, solar_a)), 1),
            evs_connected=max(0, min(4, evs_connected)),
        )
        samples.append(entry)
    if not samples:
        return {"status": "empty", "count": 0}
    core.dataset_samples = samples
    core.dataset_index = 0
    core.active_scenario = "real_data_replay"
    core.add_alert("info", "dataset", f"Replaying uploaded real meter CSV ({len(samples)} rows).")
    return {"status": "replaying", "count": len(samples)}

class GridVoltageRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    voltage_v: float

@router.post("/api/grid/voltage", dependencies=[Depends(require_api_key)])
def set_grid_voltage(request: Request, req: GridVoltageRequest) -> dict:
    core = request.app.state.core
    v = round(max(360.0, min(420.0, req.voltage_v)), 1)
    core.voltage_v = v
    eff = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, v)
    status = core._grid_quality_status()
    if v < 380.0:
        core.add_alert(
            "warning",
            "grid-meter",
            f"Under-voltage sag ({v:.1f} V < 380 V): feeder derated to {eff:.1f} A.",
        )
    elif v > 415.0:
        core.add_alert("warning", "grid-meter", f"Grid voltage swell: {v:.1f} V (nominal 400 V).")
    else:
        core.add_alert("info", "grid-meter", f"Grid voltage set to {v:.1f} V (nominal).")
    core.run_control_cycle()
    return {"voltage_v": v, "effective_feeder_limit_a": eff, "grid_quality_status": status}

@router.post("/api/bess/auto", dependencies=[Depends(require_api_key)])
def set_auto_bess(request: Request, enabled: bool = True) -> dict:
    core = request.app.state.core
    core.auto_bess_enabled = enabled
    core.add_alert("info", "bess", f"Auto-BESS {'enabled (solar capture + peak shaving)' if enabled else 'disabled (manual mode)'}.")
    core.run_control_cycle()
    return {"auto_bess_enabled": core.auto_bess_enabled}

@router.post("/api/derating/auto", dependencies=[Depends(require_api_key)])
def set_auto_thermal(request: Request, enabled: bool = True) -> dict:
    core = request.app.state.core
    core.auto_thermal_enabled = enabled
    core.add_alert("info", "thermal", f"Auto transformer thermal physics {'enabled' if enabled else 'disabled'}.")
    core.run_control_cycle()
    return {"auto_thermal_enabled": core.auto_thermal_enabled}

@router.post("/api/dataset/preset", dependencies=[Depends(require_api_key)])
def replay_preset_dataset(request: Request, name: str = "uci_kaggle_24h") -> dict:
    from backend.scenario_orchestrator import load_dataset_by_name

    core = request.app.state.core
    samples = load_dataset_by_name(name)
    if not samples:
        raise HTTPException(status_code=404, detail=f"Unknown or empty dataset '{name}'")
    core.dataset_samples = samples
    core.dataset_index = 0
    core.active_scenario = "real_data_replay"
    core.add_alert("info", "dataset", f"Replaying real dataset '{name}' ({len(samples)} intervals).")
    core.run_control_cycle()
    return {"status": "replaying", "dataset": name, "count": len(samples)}
