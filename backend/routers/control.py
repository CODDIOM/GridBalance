"""Operator control, scenario, DER (Solar/BESS), and EVSE action endpoints."""

from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend.routers.security import require_api_key
from shared.models import AllocationMode, EVSEStatus

router = APIRouter(dependencies=[Depends(require_api_key)])


class ModeRequest(BaseModel):
    mode: AllocationMode


class ScenarioRequest(BaseModel):
    scenario: str


class EVSEActionRequest(BaseModel):
    action: str  # "plug", "unplug", "disconnect", "reconnect", "set_soc", "set_phase", "set_schedule", "set_v2g"
    soc_pct: Optional[float] = None
    target_soc_pct: Optional[float] = None
    departure_minutes: Optional[int] = None
    priority: Optional[int] = None
    phases: Optional[int] = None
    assigned_phase: Optional[str] = None
    v2g_enabled: Optional[bool] = None
    v2g_discharge_a: Optional[float] = None


class RemoteStartRequest(BaseModel):
    idTag: str = "RFID-DEMO-01"
    connectorId: int = 1
    vehicle_model: Optional[str] = None
    initial_soc: Optional[float] = None


class SpotTariffRequest(BaseModel):
    spot_price_tl: Optional[float] = None


class DeratingRequest(BaseModel):
    transformer_temp_c: float


class SolarRequest(BaseModel):
    solar_generation_a: float


class BessRequest(BaseModel):
    bess_discharge_a: float
    bess_soc_pct: Optional[float] = None


class SimSpeedRequest(BaseModel):
    speed_multiplier: float = 1.0
    paused: bool = False


@router.post("/api/derating")
def set_derating(request: Request, req: DeratingRequest) -> dict:
    core = request.app.state.core
    core.transformer_temp_c = max(20.0, min(105.0, req.transformer_temp_c))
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
    return {"transformer_temp_c": core.transformer_temp_c, "effective_feeder_limit_a": eff}


@router.post("/api/solar")
def set_solar(request: Request, req: SolarRequest) -> dict:
    core = request.app.state.core
    core.solar_generation_a = round(max(0.0, min(40.0, req.solar_generation_a)), 1)
    core.run_control_cycle()
    core.add_alert("info", "solar-pv", f"Solar PV self-consumption offset set to {core.solar_generation_a:.1f} A.")
    return {"solar_generation_a": core.solar_generation_a}


@router.post("/api/bess")
def set_bess(request: Request, req: BessRequest) -> dict:
    core = request.app.state.core
    core.bess_discharge_a = round(max(0.0, min(20.0, req.bess_discharge_a)), 1)
    if req.bess_soc_pct is not None:
        core.bess_soc_pct = round(max(0.0, min(100.0, req.bess_soc_pct)), 1)
    core.run_control_cycle()
    core.add_alert(
        "info",
        "bess",
        f"Stationary BESS discharging {core.bess_discharge_a:.1f} A (SoC {core.bess_soc_pct:.1f}%).",
    )
    return {"bess_discharge_a": core.bess_discharge_a, "bess_soc_pct": core.bess_soc_pct}


@router.post("/api/mode")
def set_mode(request: Request, req: ModeRequest) -> dict:
    core = request.app.state.core
    core.allocation_mode = req.mode
    core.add_alert("info", "operator", f"Allocation mode switched to {req.mode.value.upper()}.")
    return {"allocation_mode": core.allocation_mode}


@router.post("/api/scenario")
def trigger_scenario(request: Request, req: ScenarioRequest) -> dict:
    core = request.app.state.core
    sc = req.scenario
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

    return {"scenario": sc}


@router.post("/api/sim/speed")
def set_sim_speed(request: Request, req: SimSpeedRequest) -> dict:
    core = request.app.state.core
    core.sim_speed_multiplier = max(0.5, min(10.0, req.speed_multiplier))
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


@router.post("/api/evse/{evse_id}/action")
def evse_action(request: Request, evse_id: str, req: EVSEActionRequest) -> dict:
    core = request.app.state.core
    payload: dict = {"type": req.action, "evse_id": evse_id}
    if req.soc_pct is not None:
        payload["soc_pct"] = req.soc_pct
    if req.target_soc_pct is not None:
        payload["target_soc_pct"] = req.target_soc_pct
        if evse_id in core.evses:
            core.evses[evse_id].target_soc_pct = max(10.0, min(100.0, float(req.target_soc_pct)))
    if req.departure_minutes is not None:
        payload["departure_minutes"] = req.departure_minutes
        if evse_id in core.evses:
            core.evses[evse_id].departure_minutes = max(5, min(1440, int(req.departure_minutes)))
    if req.priority is not None:
        payload["priority"] = max(1, min(5, req.priority))
        if evse_id in core.evses:
            core.evses[evse_id].priority = payload["priority"]
    if req.phases is not None:
        payload["phases"] = 1 if int(req.phases) == 1 else 3
        if evse_id in core.evses:
            core.evses[evse_id].phases = payload["phases"]
    if req.assigned_phase is not None:
        payload["assigned_phase"] = req.assigned_phase
        if evse_id in core.evses and req.assigned_phase in ("L1", "L2", "L3"):
            core.evses[evse_id].assigned_phase = req.assigned_phase
    if req.v2g_enabled is not None:
        payload["v2g_enabled"] = req.v2g_enabled
    if req.v2g_discharge_a is not None:
        payload["v2g_discharge_a"] = req.v2g_discharge_a
    core._send_sim_action(payload)
    core.add_alert("info", evse_id, f"Operator action '{req.action}' sent to {evse_id}.")
    return {"status": "sent", "payload": payload}


@router.post("/api/evse/{evse_id}/remote-start")
def remote_start_transaction(request: Request, evse_id: str, req: RemoteStartRequest) -> dict:
    core = request.app.state.core
    plug_payload: dict = {"type": "plug", "evse_id": evse_id}
    if req.initial_soc is not None:
        soc = round(max(5.0, min(95.0, req.initial_soc)), 1)
        plug_payload["soc_pct"] = soc
        if evse_id in core.evses:
            core.evses[evse_id].soc_pct = soc
            core.evses[evse_id].connected_vehicle = True
    core._send_sim_action(plug_payload)
    ocpp_cmd = {
        "action": "RemoteStartTransaction",
        "connectorId": req.connectorId,
        "idTag": req.idTag,
        "vehicleModel": req.vehicle_model,
    }
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "RemoteStartTransaction", ocpp_cmd)
    model_note = f", model={req.vehicle_model}" if req.vehicle_model else ""
    core.add_alert("info", evse_id, f"OCPP 1.6J RemoteStartTransaction accepted (idTag={req.idTag}{model_note}).")
    return {"status": "Accepted", "ocpp": ocpp_cmd}


@router.post("/api/tariff/spot")
def set_spot_tariff(request: Request, req: SpotTariffRequest) -> dict:
    core = request.app.state.core
    if req.spot_price_tl is None:
        core.spot_price_override_tl = None
        core.add_alert("info", "tariff", "Restored automatic ToU tariff schedule.")
    else:
        core.spot_price_override_tl = round(max(0.1, min(25.0, req.spot_price_tl)), 2)
        core.add_alert("info", "tariff", f"Dynamic spot tariff active: {core.spot_price_override_tl:.2f} TL/kWh.")
    tier, rate = core._tou_tariff()
    return {"tariff_tier": tier, "tariff_rate_per_kwh": rate}


@router.post("/api/evse/{evse_id}/remote-stop")
def remote_stop_transaction(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    core._send_sim_action({"type": "unplug", "evse_id": evse_id})
    ocpp_cmd = {"action": "RemoteStopTransaction", "transactionId": 1}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "RemoteStopTransaction", ocpp_cmd)
    core.add_alert("info", evse_id, "OCPP 1.6J RemoteStopTransaction accepted.")
    return {"status": "Accepted", "ocpp": ocpp_cmd}


@router.post("/api/evse/{evse_id}/reset")
def reset_evse(request: Request, evse_id: str, reset_type: str = "Soft") -> dict:
    core = request.app.state.core
    core._send_sim_action({"type": "unplug", "evse_id": evse_id})
    ocpp_cmd = {"action": "Reset", "type": reset_type}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "Reset", ocpp_cmd)
    core.add_alert("warning", evse_id, f"OCPP 1.6J Reset ({reset_type}) accepted.")
    return {"status": "Accepted", "ocpp": ocpp_cmd}


class BaseLoadRequest(BaseModel):
    base_load_a: float


@router.post("/api/sim/base-load", dependencies=[Depends(require_api_key)])
def set_base_load(request: Request, req: BaseLoadRequest) -> dict:
    core = request.app.state.core
    val = round(max(5.0, min(95.0, req.base_load_a)), 1)
    core.base_load_a = val
    core._send_sim_action({"type": "set_base_load", "base_load_a": val})
    core.add_alert("info", "operator", f"Building base load adjusted to {val:.1f} A.")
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
    core.add_alert("info", "operator", "Demo KPIs, DER offsets, and alert feed reset.")
    return {"status": "reset"}


class DatasetReplayRequest(BaseModel):
    samples: list[dict]


@router.post("/api/dataset/replay", dependencies=[Depends(require_api_key)])
def replay_custom_dataset(request: Request, req: DatasetReplayRequest) -> dict:
    core = request.app.state.core
    if not req.samples:
        return {"status": "empty", "count": 0}
    core.dataset_samples = req.samples
    core.dataset_index = 0
    core.active_scenario = "real_data_replay"
    core.add_alert("info", "dataset", f"Replaying uploaded real meter CSV ({len(req.samples)} rows).")
    return {"status": "replaying", "count": len(req.samples)}


class GridVoltageRequest(BaseModel):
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
    return {"voltage_v": v, "effective_feeder_limit_a": eff, "grid_quality_status": status}


@router.post("/api/evse/{evse_id}/fault", dependencies=[Depends(require_api_key)])
def inject_evse_fault(request: Request, evse_id: str, active: bool = True) -> dict:
    core = request.app.state.core
    if active:
        core._send_sim_action({"type": "fault", "evse_id": evse_id})
        if evse_id in core.evses:
            core.evses[evse_id].status = EVSEStatus.OFFLINE
            core.evses[evse_id].current_a = 0.0
            core.evses[evse_id].power_kw = 0.0
        core.add_alert("critical", evse_id, f"Ground-fault / contactor trip on {evse_id} — output cut to 0 A.")
    else:
        core._send_sim_action({"type": "clear_fault", "evse_id": evse_id})
        if evse_id in core.evses:
            core.evses[evse_id].status = EVSEStatus.CHARGING if core.evses[evse_id].connected_vehicle else EVSEStatus.IDLE
        core.add_alert("info", evse_id, f"Fault cleared on {evse_id}; charger restored.")
    core.run_control_cycle()
    return {"evse_id": evse_id, "fault_active": active}


@router.post("/api/bess/auto", dependencies=[Depends(require_api_key)])
def set_auto_bess(request: Request, enabled: bool = True) -> dict:
    core = request.app.state.core
    core.auto_bess_enabled = enabled
    core.add_alert("info", "bess", f"Auto-BESS {'enabled (solar capture + peak shaving)' if enabled else 'disabled (manual mode)'}.")
    return {"auto_bess_enabled": core.auto_bess_enabled}


@router.post("/api/phases/auto-balance", dependencies=[Depends(require_api_key)])
def auto_balance_phases(request: Request) -> dict:
    core = request.app.state.core
    phases = ("L1", "L2", "L3")
    reassigned: dict[str, str] = {}
    idx = 0
    for evse_id, evse in sorted(core.evses.items()):
        if evse.phases == 1:
            target_phase = phases[idx % 3]
            evse.assigned_phase = target_phase
            core._send_sim_action({"type": "set_phase", "evse_id": evse_id, "phases": 1, "assigned_phase": target_phase})
            reassigned[evse_id] = target_phase
            idx += 1
    core.add_alert("info", "phase-monitor", f"Auto-balanced 1-phase EVSEs across L1/L2/L3: {reassigned or 'all 3-phase'}.")
    core.run_control_cycle()
    return {"reassigned": reassigned}


@router.post("/api/derating/auto", dependencies=[Depends(require_api_key)])
def set_auto_thermal(request: Request, enabled: bool = True) -> dict:
    core = request.app.state.core
    core.auto_thermal_enabled = enabled
    core.add_alert("info", "thermal", f"Auto transformer thermal physics {'enabled' if enabled else 'disabled'}.")
    return {"auto_thermal_enabled": core.auto_thermal_enabled}


@router.post("/api/evse/{evse_id}/trigger-meter")
def trigger_meter_values(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    ev = core.evses.get(evse_id)
    meter = {
        "requestedMessage": "MeterValues",
        "current_a": round(ev.current_a, 2) if ev else 0.0,
        "power_kw": round(ev.power_kw, 2) if ev else 0.0,
        "soc_pct": round(ev.soc_pct, 1) if ev else 0.0,
        "voltage_v": round(core.voltage_v, 1),
    }
    core.last_commands[evse_id] = {"action": "TriggerMessage", **meter}
    core.log_ocpp(evse_id, "TriggerMessage", meter)
    return {"status": "Accepted", "evse_id": evse_id, "meter": meter}


@router.post("/api/evse/{evse_id}/get-config")
def get_evse_configuration(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    cfg = {
        "MeterValueSampleInterval": 2,
        "NumberOfConnectors": 1,
        "ChargeProfileMaxStackLevel": 3,
        "SupportedFeatureProfiles": "Core,SmartCharging,RemoteTrigger",
    }
    core.last_commands[evse_id] = {"action": "GetConfiguration", "configurationKey": cfg}
    core.log_ocpp(evse_id, "GetConfiguration", cfg)
    return {"status": "Accepted", "evse_id": evse_id, "configuration": cfg}


@router.post("/api/evses/bulk", dependencies=[Depends(require_api_key)])
def bulk_evse_action(request: Request, action: str = "plug") -> dict:
    core = request.app.state.core
    connected = action == "plug"
    for evse_id, ev in core.evses.items():
        ev.connected_vehicle = connected
        core._send_sim_action({"type": "plug" if connected else "unplug", "evse_id": evse_id})
    core.add_alert("info", "fleet", f"Bulk fleet action '{action}' applied to all {len(core.evses)} EVSEs.")
    core.run_control_cycle()
    return {"action": action, "evse_count": len(core.evses)}


@router.post("/api/evse/{evse_id}/availability", dependencies=[Depends(require_api_key)])
def change_evse_availability(request: Request, evse_id: str, type: str = "Operative") -> dict:
    core = request.app.state.core
    inop = type.lower() == "inoperative"
    if evse_id in core.evses:
        ev = core.evses[evse_id]
        ev.status = EVSEStatus.OFFLINE if inop else (EVSEStatus.CHARGING if ev.connected_vehicle else EVSEStatus.IDLE)
        if inop:
            ev.current_a = 0.0
            ev.power_kw = 0.0
    ocpp_cmd = {"action": "ChangeAvailability", "connectorId": 1, "type": "Inoperative" if inop else "Operative"}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "ChangeAvailability", ocpp_cmd)
    core.run_control_cycle()
    return {"status": "Accepted", "evse_id": evse_id, "type": ocpp_cmd["type"]}


@router.post("/api/evse/{evse_id}/unlock")
def unlock_connector(request: Request, evse_id: str, connector_id: int = 1) -> dict:
    core = request.app.state.core
    if evse_id in core.evses:
        core.evses[evse_id].connected_vehicle = False
    core._send_sim_action({"type": "unplug", "evse_id": evse_id})
    ocpp_cmd = {"action": "UnlockConnector", "connectorId": connector_id}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "UnlockConnector", ocpp_cmd)
    core.run_control_cycle()
    return {"status": "Unlocked", "evse_id": evse_id, "connectorId": connector_id}


@router.post("/api/evse/{evse_id}/clear-cache")
def clear_ocpp_cache(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    ocpp_cmd = {"action": "ClearCache", "status": "Accepted"}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "ClearCache", ocpp_cmd)
    return {"status": "Accepted", "evse_id": evse_id}


@router.post("/api/dataset/preset", dependencies=[Depends(require_api_key)])
def replay_preset_dataset(request: Request, name: str = "uci_kaggle_24h") -> dict:
    from backend.scenario_orchestrator import load_dataset_by_name

    core = request.app.state.core
    samples = load_dataset_by_name(name)
    core.dataset_samples = samples
    core.dataset_index = 0
    core.active_scenario = "real_data_replay"
    core.add_alert("info", "dataset", f"Replaying real dataset '{name}' ({len(samples)} intervals).")
    core.run_control_cycle()
    return {"status": "replaying", "dataset": name, "count": len(samples)}
