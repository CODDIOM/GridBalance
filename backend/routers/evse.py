"""EVSE control, OCPP 1.6J remote commands, fault injection, and fleet bulk endpoints."""

from __future__ import annotations

import math
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from backend.ocpp_auth import get_auth_store
from backend.ocpp_availability import get_availability_store
from backend.ocpp_certificates import get_certificate_store
from backend.ocpp_data_transfer import get_data_transfer_store
from backend.ocpp_display import get_display_store
from backend.ocpp_events import get_event_store
from backend.ocpp_firmware import get_firmware_store
from backend.ocpp_logs import get_log_store
from backend.ocpp_monitoring import get_monitoring_store
from backend.ocpp_network import get_network_store
from backend.ocpp_reservation import get_reservation_store
from backend.ocpp_security_events import get_security_event_store
from backend.ocpp_transactions import get_transaction_registry
from backend.ocpp_unlock import get_unlock_store
from backend.ocpp_variables import get_variable_store
from backend.routers.security import require_api_key
from shared.models import EVSEStatus, utc_now_iso

router = APIRouter(dependencies=[Depends(require_api_key)])

def _require_evse(core: Any, evse_id: str) -> Any:
    """Reject EVSE-scoped commands for ids that do not exist in the fleet."""
    evse = core.evses.get(evse_id)
    if evse is None:
        raise HTTPException(status_code=404, detail=f"Unknown EVSE {evse_id}")
    return evse

class EVSEActionRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    action: str
    soc_pct: Optional[float] = None
    target_soc_pct: Optional[float] = None
    departure_minutes: Optional[int] = None
    priority: Optional[int] = None
    phases: Optional[int] = None
    assigned_phase: Optional[str] = None
    v2g_enabled: Optional[bool] = None
    v2g_discharge_a: Optional[float] = None

class RemoteStartRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    idTag: str = "RFID-DEMO-01"
    connectorId: int = 1
    vehicle_model: Optional[str] = None
    initial_soc: Optional[float] = None

@router.post("/api/evse/{evse_id}/action")
def evse_action(request: Request, evse_id: str, req: EVSEActionRequest) -> dict:
    core = request.app.state.core
    evse = core.evses.get(evse_id)
    if evse is None:
        raise HTTPException(status_code=404, detail=f"Unknown EVSE {evse_id}")
    payload: dict = {"type": req.action, "evse_id": evse_id}
    if req.soc_pct is not None:
        low, high = (5.0, 95.0) if req.action == "plug" else (0.0, 100.0)
        soc = round(max(low, min(high, float(req.soc_pct))), 1)
        payload["soc_pct"] = soc
        evse.soc_pct = soc
    if req.target_soc_pct is not None:
        target = round(max(10.0, min(100.0, float(req.target_soc_pct))), 1)
        payload["target_soc_pct"] = target
        evse.target_soc_pct = target
    if req.departure_minutes is not None:
        departure = max(5, min(1440, int(req.departure_minutes)))
        payload["departure_minutes"] = departure
        evse.departure_minutes = departure
    if req.priority is not None:
        priority = max(1, min(5, req.priority))
        payload["priority"] = priority
        evse.priority = priority
    if req.phases is not None:
        phases = 1 if int(req.phases) == 1 else 3
        payload["phases"] = phases
        evse.phases = phases
    if req.assigned_phase is not None and req.assigned_phase in ("L1", "L2", "L3"):
        payload["assigned_phase"] = req.assigned_phase
        evse.assigned_phase = req.assigned_phase
    if req.action == "set_v2g":
        enabled = bool(req.v2g_enabled) if req.v2g_enabled is not None else False
        raw_discharge = req.v2g_discharge_a
        if raw_discharge is None:
            if enabled and evse is not None and evse.v2g_discharge_a > 0:
                raw_discharge = evse.v2g_discharge_a
            else:
                raw_discharge = 10.0 if enabled else 0.0
        discharge = round(max(0.0, min(16.0, float(raw_discharge))), 1) if enabled else 0.0
        payload["v2g_enabled"] = enabled
        payload["v2g_discharge_a"] = discharge
        if evse is not None:
            evse.v2g_enabled = enabled
            evse.v2g_discharge_a = discharge
    core._send_sim_action(payload)
    core.add_alert("info", evse_id, f"Operator action '{req.action}' sent to {evse_id}.")
    core.run_control_cycle()
    return {"status": "sent", "payload": payload}

@router.post("/api/evse/{evse_id}/remote-start")
def remote_start_transaction(request: Request, evse_id: str, req: RemoteStartRequest) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    plug_payload: dict = {"type": "plug", "evse_id": evse_id}
    if req.initial_soc is not None:
        soc = round(max(5.0, min(95.0, req.initial_soc)), 1)
        plug_payload["soc_pct"] = soc
        if evse_id in core.evses:
            core.evses[evse_id].soc_pct = soc
    if evse_id in core.evses:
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
    core.run_control_cycle()
    return {"status": "Accepted", "ocpp": ocpp_cmd}

@router.post("/api/evse/{evse_id}/remote-stop")
def remote_stop_transaction(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core._send_sim_action({"type": "unplug", "evse_id": evse_id})
    ocpp_cmd = {"action": "RemoteStopTransaction", "transactionId": 1}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "RemoteStopTransaction", ocpp_cmd)
    core.add_alert("info", evse_id, "OCPP 1.6J RemoteStopTransaction accepted.")
    core.run_control_cycle()
    return {"status": "Accepted", "ocpp": ocpp_cmd}

@router.post("/api/evse/{evse_id}/cap")
def set_evse_manual_cap(request: Request, evse_id: str, cap_a: Optional[float] = None) -> dict:
    """Pin or clear a per-EVSE manual amperage ceiling (6–32 A); surplus headroom redistributes."""
    core = request.app.state.core
    if evse_id not in core.evses:
        raise HTTPException(status_code=404, detail=f"Unknown EVSE {evse_id}")
    if cap_a is None:
        core.evses[evse_id].manual_cap_a = None
        core.add_alert("info", evse_id, f"Per-EVSE manual cap cleared on {evse_id}.")
    else:
        try:
            requested = float(cap_a)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="cap_a must be a number") from None
        if not math.isfinite(requested):
            raise HTTPException(status_code=400, detail="cap_a must be a finite number")
        pinned = round(max(6.0, min(32.0, requested)), 1)
        core.evses[evse_id].manual_cap_a = pinned
        core.add_alert("info", evse_id, f"Per-EVSE manual cap pinned to {pinned:.1f} A on {evse_id}.")
    core.run_control_cycle()
    return {"evse_id": evse_id, "manual_cap_a": core.evses[evse_id].manual_cap_a}

@router.post("/api/evse/{evse_id}/reset")
def reset_evse(request: Request, evse_id: str, reset_type: str = "Soft") -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    # Soft reset restores the bay (same result as the static demo): clear a latched fault and
    # reconnect a dropped MQTT link instead of unplugging the vehicle.
    core._send_sim_action({"type": "clear_fault", "evse_id": evse_id})
    core._send_sim_action({"type": "reconnect", "evse_id": evse_id})
    reset_kind = reset_type if reset_type in ("Soft", "Hard") else "Soft"
    ocpp_cmd = {"action": "Reset", "type": reset_kind}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "Reset", ocpp_cmd)
    core.add_alert("warning", evse_id, f"OCPP 1.6J Reset ({reset_type}) accepted.")
    core.run_control_cycle()
    return {"status": "Accepted", "ocpp": ocpp_cmd}

@router.post("/api/evse/{evse_id}/fault")
def inject_evse_fault(request: Request, evse_id: str, active: bool = True) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    active_flag = bool(active)
    if active_flag:
        core._send_sim_action({"type": "fault", "evse_id": evse_id})
        if evse_id in core.evses:
            core.evses[evse_id].status = EVSEStatus.OFFLINE
            core.evses[evse_id].current_a = 0.0
            core.evses[evse_id].power_kw = 0.0
        core.offline_detected_at.setdefault(evse_id, time.monotonic())
        core.add_alert("critical", evse_id, f"Ground-fault / contactor trip on {evse_id} — output cut to 0 A.")
    else:
        core._send_sim_action({"type": "clear_fault", "evse_id": evse_id})
        if evse_id in core.evses:
            core.evses[evse_id].status = EVSEStatus.CHARGING if core.evses[evse_id].connected_vehicle else EVSEStatus.IDLE
        core.last_seen[evse_id] = time.monotonic()
        core.offline_detected_at.pop(evse_id, None)
        core.add_alert("info", evse_id, f"Fault cleared on {evse_id}; charger restored.")
    core.run_control_cycle()
    return {"evse_id": evse_id, "fault_active": active_flag}

@router.post("/api/phases/auto-balance")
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

@router.post("/api/evse/{evse_id}/trigger-meter")
def trigger_meter_values(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    ev = core.evses.get(evse_id)
    meter = {
        "requestedMessage": "MeterValues",
        "current_a": round(max(0.0, min(100.0, ev.current_a if ev else 0.0)), 2),
        "power_kw": round(max(0.0, ev.power_kw if ev else 0.0), 2),
        "soc_pct": round(max(0.0, min(100.0, ev.soc_pct if ev else 0.0)), 1),
        "voltage_v": round(max(0.0, min(1000.0, core.voltage_v)), 1),
    }
    core.last_commands[evse_id] = {"action": "TriggerMessage", **meter}
    core.log_ocpp(evse_id, "TriggerMessage", meter)
    return {"status": "Accepted", "evse_id": evse_id, "meter": meter}

@router.post("/api/evse/{evse_id}/get-config")
def get_evse_configuration(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    cfg = {
        "MeterValueSampleInterval": 2,
        "NumberOfConnectors": 1,
        "ChargeProfileMaxStackLevel": 3,
        "SupportedFeatureProfiles": "Core,SmartCharging,RemoteTrigger",
    }
    core.last_commands[evse_id] = {"action": "GetConfiguration", "configurationKey": cfg}
    core.log_ocpp(evse_id, "GetConfiguration", {"configurationKey": cfg})
    return {"status": "Accepted", "evse_id": evse_id, "configuration": cfg}

@router.post("/api/evses/bulk")
def bulk_evse_action(request: Request, action: str = "plug") -> dict:
    core = request.app.state.core
    connected = action == "plug"
    for evse_id, ev in core.evses.items():
        ev.connected_vehicle = connected
        core._send_sim_action({"type": "plug" if connected else "unplug", "evse_id": evse_id})
    core.add_alert("info", "fleet", f"Bulk fleet action '{action}' applied to all {len(core.evses)} EVSEs.")
    core.run_control_cycle()
    return {"action": action, "evse_count": len(core.evses)}

@router.post("/api/evse/{evse_id}/availability")
def change_evse_availability(request: Request, evse_id: str, type: str = "Operative") -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    inop = str(type).strip().lower() == "inoperative"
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
    _require_evse(core, evse_id)
    if evse_id in core.evses:
        core.evses[evse_id].connected_vehicle = False
    core._send_sim_action({"type": "unplug", "evse_id": evse_id})
    connector = connector_id if isinstance(connector_id, int) and connector_id > 0 else 1
    ocpp_cmd = {"action": "UnlockConnector", "connectorId": connector}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "UnlockConnector", ocpp_cmd)
    core.run_control_cycle()
    return {"status": "Unlocked", "evse_id": evse_id, "connectorId": connector_id}

@router.post("/api/evse/{evse_id}/clear-cache")
def clear_ocpp_cache(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    ocpp_cmd = {"action": "ClearCache", "status": "Accepted"}
    core.last_commands[evse_id] = ocpp_cmd
    core.log_ocpp(evse_id, "ClearCache", ocpp_cmd)
    return {"status": "Accepted", "evse_id": evse_id}

@router.post("/api/evse/{evse_id}/ocpp201/security-event")
def ocpp201_security_event(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    payload = {"type": "FirmwareUpdated", "techInfo": "OCPP 2.0.1 TLS 1.3 security verification"}
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "SecurityEventNotification", payload)
    core.add_alert("info", evse_id, f"OCPP 2.0.1 SecurityEvent ({payload['type']}) verified.")
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.post("/api/evse/{evse_id}/ocpp201/transaction-event")
def ocpp201_transaction_event(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    ev = core.evses.get(evse_id)
    payload = {
        "eventType": "Updated", "triggerReason": "MeterValuePeriodic",
        "current_a": round(max(0.0, min(100.0, ev.current_a if ev else 0.0)), 2),
        "soc_pct": round(max(0.0, min(100.0, ev.soc_pct if ev else 0.0)), 1),
    }
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "TransactionEvent:Updated", payload)
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.post("/api/evse/{evse_id}/ocpp201/get-variables")
def ocpp201_get_variables(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    ev = core.evses.get(evse_id)
    limit = round(max(6.0, min(32.0, ev.allocated_limit_a if ev else 32.0)), 1)
    payload = {"getVariableResult": [
        {"attributeStatus": "Accepted", "variable": "MaxCurrentA", "attributeValue": f"{limit:.1f}"},
        {"attributeStatus": "Accepted", "variable": "ChargingRateUnit", "attributeValue": "A"},
    ]}
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "GetVariables", payload)
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.post("/api/evse/{evse_id}/ocpp201/set-variables")
def ocpp201_set_variables(
    request: Request, evse_id: str, variable: str = "MaxCurrentA", value: str = "16.0"
) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    if variable == "MaxCurrentA":
        try:
            limit_a = float(value)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Invalid numeric value for MaxCurrentA") from exc
        if not math.isfinite(limit_a) or limit_a < 6.0 or limit_a > 32.0:
            raise HTTPException(status_code=400, detail="MaxCurrentA must stay within IEC 61851-1 bounds (6.0-32.0 A)")
        if evse_id in core.evses:
            core.evses[evse_id].allocated_limit_a = round(max(6.0, min(32.0, limit_a)), 1)
    payload = {
        "setVariableResult": [{
            "attributeStatus": "Accepted", "component": "SmartChargingCtrlr",
            "variable": variable, "attributeValue": value,
        }]
    }
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "SetVariables", payload)
    core.add_alert("info", evse_id, f"OCPP 2.0.1 SetVariables ({variable}={value}) applied.")
    core.run_control_cycle()
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.post("/api/evse/{evse_id}/ocpp201/notify-report")
def ocpp201_notify_report(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    ev = core.evses.get(evse_id)
    payload = {
        "requestId": 1,
        "seqNo": 0,
        "reportData": [
            {
                "component": {"name": "EVSE", "evse": {"id": evse_id}},
                "variable": {"name": "DeviceModelState"},
                "variableAttribute": [
                    {
                        "status": ev.status.value if ev else "idle",
                        "allocatedLimitA": ev.allocated_limit_a if ev else 32.0,
                        "currentA": ev.current_a if ev else 0.0,
                        "phases": ev.phases if ev else 3,
                        "assignedPhase": ev.assigned_phase if ev else "L1",
                        "v2gEnabled": ev.v2g_enabled if ev else False,
                        "socPct": ev.soc_pct if ev else 0.0,
                        "firmwareVersion": "v3.28.0",
                    }
                ],
            }
        ],
    }
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "NotifyReport", payload)
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.post("/api/evse/{evse_id}/ocpp201/boot-notification")
def ocpp201_boot_notification(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    payload = {
        "reason": "PowerUp",
        "interval": 10,
        "currentTime": utc_now_iso(),
        "chargingStation": {
            "model": "GridBalance-AC32",
            "vendorName": "GridBalance-IoT",
            "firmwareVersion": "v3.29.0",
            "modem": {"iccid": "TR-IST-001"},
        },
    }
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "BootNotification", payload)
    core.add_alert("info", evse_id, "OCPP 2.0.1 BootNotification Accepted (interval=10s).")
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.post("/api/evse/{evse_id}/ocpp201/heartbeat")
def ocpp201_heartbeat(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    payload = {"currentTime": utc_now_iso(), "interval": 6}
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "Heartbeat", payload)
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}

@router.get("/api/evse/{evse_id}/ocpp201")
def get_ocpp201_device_model(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    ev = _require_evse(core, evse_id)
    return {
        "protocol": "ocpp2.0.1",
        "evse_id": evse_id,
        "chargingStation": {"model": "GridBalance-AC32", "vendorName": "GridBalance-IoT", "firmwareVersion": get_firmware_store(core).current_version(evse_id)},
        "variables": {
            "MaxCurrentA": ev.allocated_limit_a,
            "ChargingRateUnit": "A",
            "Phases": ev.phases,
            "AssignedPhase": ev.assigned_phase,
            "V2GEnabled": ev.v2g_enabled,
            "SoCPct": ev.soc_pct,
            "TargetSoCPct": ev.target_soc_pct,
            "ConnectedVehicle": ev.connected_vehicle,
        },
        "last_command": core.last_commands.get(evse_id),
        "local_auth_list": get_auth_store(core).summary(evse_id),
        "reservations": get_reservation_store(core).summary(evse_id),
        "firmware": get_firmware_store(core).summary(evse_id),
        "certificates": get_certificate_store(core).summary(evse_id),
        "monitors": get_monitoring_store(core).summary(evse_id),
        "transactions": get_transaction_registry(core).summary(evse_id),
        "display_messages": get_display_store(core).summary(evse_id),
        "logs": get_log_store(core).summary(evse_id),
        "security_events": get_security_event_store(core).summary(evse_id),
        "events": get_event_store(core).summary(evse_id),
        "availability": get_availability_store(core).summary(evse_id),
        "network_profiles": get_network_store(core).summary(evse_id),
        "unlocks": get_unlock_store(core).summary(evse_id),
        "data_transfer": get_data_transfer_store(core).summary(evse_id),
        "device_variables": get_variable_store(core).summary(evse_id),
    }

@router.post("/api/evse/{evse_id}/ocpp201/status-notification")
def ocpp201_status_notification(request: Request, evse_id: str) -> dict:
    core = request.app.state.core
    _require_evse(core, evse_id)
    ev = core.evses.get(evse_id)
    core.last_seen[evse_id] = time.monotonic()
    core.offline_detected_at.pop(evse_id, None)
    connector_status = "Available"
    if ev is not None:
        if ev.status == EVSEStatus.OFFLINE:
            connector_status = "Faulted"
        elif ev.connected_vehicle:
            connector_status = "Occupied"
    payload = {"timestamp": utc_now_iso(), "connectorStatus": connector_status, "evseId": evse_id, "connectorId": 1}
    core.last_commands[evse_id] = payload
    core.log_ocpp(evse_id, "StatusNotification", payload)
    return {"status": "Accepted", "evse_id": evse_id, "protocol": "ocpp2.0.1", "payload": payload}
