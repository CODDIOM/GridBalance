"""Lightweight OCPP 1.6J WebSocket Charge Point Adapter for GridBalance-IoT."""

from __future__ import annotations

import hashlib
import json
import time
from typing import TYPE_CHECKING

from fastapi import WebSocket, WebSocketDisconnect

from shared.config import three_phase_kw
from shared.models import EVSEStatus, utc_now_iso

if TYPE_CHECKING:
    from backend.control_core import ControlCoreState

_OCPP_STATUS_MAP: dict[str, EVSEStatus] = {
    "Available": EVSEStatus.IDLE,
    "Preparing": EVSEStatus.IDLE,
    "Charging": EVSEStatus.CHARGING,
    "SuspendedEVSE": EVSEStatus.PAUSED_BY_LB,
    "SuspendedEV": EVSEStatus.PAUSED_BY_LB,
    "Finishing": EVSEStatus.FULL,
    "Faulted": EVSEStatus.OFFLINE,
    "Unavailable": EVSEStatus.OFFLINE,
}


def process_ocpp_frame(evse_id: str, raw: str, core: ControlCoreState) -> str | None:
    """Parse an OCPP 1.6J CALL frame and return a serialized CALLRESULT/CALLERROR."""
    try:
        frame = json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None

    if not isinstance(frame, list) or len(frame) < 4 or frame[0] != 2:
        return None

    unique_id = str(frame[1])
    action = str(frame[2])
    payload = frame[3] if isinstance(frame[3], dict) else {}
    now_iso = utc_now_iso()

    if action == "BootNotification":
        core.last_seen[evse_id] = time.monotonic()
        core.add_alert("info", evse_id, f"OCPP 1.6J BootNotification accepted ({payload.get('chargePointModel', 'CP')}).")
        return json.dumps([3, unique_id, {"status": "Accepted", "currentTime": now_iso, "interval": 10}])

    if action == "Heartbeat":
        core.last_seen[evse_id] = time.monotonic()
        return json.dumps([3, unique_id, {"currentTime": now_iso}])

    if action == "StatusNotification":
        ocpp_status = str(payload.get("status", "Available"))
        mapped = _OCPP_STATUS_MAP.get(ocpp_status, EVSEStatus.IDLE)
        if evse_id in core.evses:
            evse = core.evses[evse_id]
            evse.status = mapped
            evse.connected_vehicle = mapped in (EVSEStatus.CHARGING, EVSEStatus.PAUSED_BY_LB, EVSEStatus.FULL)
            core.last_seen[evse_id] = time.monotonic()
        return json.dumps([3, unique_id, {}])

    if action == "MeterValues":
        if evse_id in core.evses:
            evse = core.evses[evse_id]
            current_a = evse.current_a
            soc_pct = evse.soc_pct
            for mv in payload.get("meterValue", []):
                for sv in mv.get("sampledValue", []):
                    measurand = sv.get("measurand", "Current.Import")
                    try:
                        val = float(sv["value"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if measurand == "Current.Import":
                        current_a = max(0.0, min(32.0, val))
                    elif measurand == "SoC":
                        soc_pct = max(0.0, min(100.0, val))
            updated = evse.model_copy(
                update={
                    "current_a": round(current_a, 1),
                    "power_kw": three_phase_kw(current_a),
                    "soc_pct": round(soc_pct, 1),
                    "status": EVSEStatus.CHARGING if current_a > 0 else evse.status,
                    "connected_vehicle": True,
                }
            )
            core.on_evse_telemetry(evse_id, updated.model_dump())
        return json.dumps([3, unique_id, {}])

    if action == "RemoteStartTransaction":
        core._send_sim_action({"type": "plug", "evse_id": evse_id})
        core.add_alert("info", evse_id, f"OCPP WS RemoteStartTransaction accepted (idTag={payload.get('idTag', 'RFID')}).")
        return json.dumps([3, unique_id, {"status": "Accepted"}])

    if action == "RemoteStopTransaction":
        core._send_sim_action({"type": "unplug", "evse_id": evse_id})
        core.add_alert("info", evse_id, "OCPP WS RemoteStopTransaction accepted.")
        return json.dumps([3, unique_id, {"status": "Accepted"}])

    if action == "GetConfiguration":
        return json.dumps(
            [
                3,
                unique_id,
                {
                    "configurationKey": [
                        {"key": "MeterValueSampleInterval", "readonly": False, "value": "2"},
                        {"key": "HeartbeatInterval", "readonly": False, "value": "6"},
                        {"key": "ChargingScheduleMaxPeriods", "readonly": True, "value": "1"},
                    ],
                    "unknownKey": [],
                },
            ]
        )

    if action == "Reset":
        reset_type = str(payload.get("type", "Soft"))
        core._send_sim_action({"type": "unplug", "evse_id": evse_id})
        core.add_alert("warning", evse_id, f"OCPP WS Reset ({reset_type}) accepted.")
        return json.dumps([3, unique_id, {"status": "Accepted"}])

    if action == "SecurityEventNotification":
        sec_type = str(payload.get("type", "SecurityEvent"))
        tech_info = str(payload.get("techInfo", "OCPP 2.0.1 security notice"))
        is_crit = any(k in sec_type.lower() for k in ("tamper", "invalid", "fail"))
        core.add_alert("critical" if is_crit else "warning", evse_id, f"OCPP SecurityEvent ({sec_type}): {tech_info}")
        core.log_ocpp(evse_id, "SecurityEventNotification", payload)
        return json.dumps([3, unique_id, {}])

    if action == "TransactionEvent":
        event_type = str(payload.get("eventType", "Updated"))
        if event_type == "Started":
            core._send_sim_action({"type": "plug", "evse_id": evse_id})
        elif event_type == "Ended":
            core._send_sim_action({"type": "unplug", "evse_id": evse_id})
        core.log_ocpp(evse_id, f"TransactionEvent:{event_type}", payload)
        return json.dumps([3, unique_id, {"totalCost": 0.0, "chargingPriority": 0}])

    if action == "GetVariables":
        req_vars = payload.get("getVariableData", [])
        results = []
        for item in req_vars:
            var_name = str(item.get("variable", {}).get("name", ""))
            if var_name == "MaxCurrentA":
                limit_str = f"{core.evses[evse_id].allocated_limit_a if evse_id in core.evses else 32.0:.1f}"
                results.append({"attributeStatus": "Accepted", "component": item.get("component", {}), "variable": item.get("variable", {}), "attributeValue": limit_str})
            elif var_name == "ChargingRateUnit":
                results.append({"attributeStatus": "Accepted", "component": item.get("component", {}), "variable": item.get("variable", {}), "attributeValue": "A"})
            else:
                results.append({"attributeStatus": "UnknownVariable", "component": item.get("component", {}), "variable": item.get("variable", {})})
        return json.dumps([3, unique_id, {"getVariableResult": results}])

    if action == "SetVariables":
        set_vars = payload.get("setVariableData", [])
        set_results = []
        for item in set_vars:
            var_obj = item.get("variable", {})
            var_name = str(var_obj.get("name", ""))
            raw_val = str(item.get("attributeValue", ""))
            if var_name == "MaxCurrentA":
                try:
                    limit_a = float(raw_val)
                except ValueError:
                    limit_a = -1.0
                if 6.0 <= limit_a <= 32.0:
                    if evse_id in core.evses:
                        core.evses[evse_id].allocated_limit_a = limit_a
                    status = "Accepted"
                else:
                    status = "Rejected"
            else:
                status = "Accepted"
            set_results.append({"attributeStatus": status, "component": item.get("component", {}), "variable": var_obj})
        core.log_ocpp(evse_id, "SetVariables", payload)
        return json.dumps([3, unique_id, {"setVariableResult": set_results}])

    if action == "NotifyReport":
        core.log_ocpp(evse_id, "NotifyReport", payload)
        return json.dumps([3, unique_id, {}])

    if action == "SignCertificate":
        csr = str(payload.get("csr", ""))
        fingerprint = hashlib.sha256(csr.encode("utf-8")).hexdigest()[:16] if csr else "empty"
        core.log_ocpp(evse_id, "SignCertificate", {"certificateType": payload.get("certificateType", "ChargingStationCertificate"), "csrSha256": fingerprint})
        core.add_alert("info", evse_id, f"OCPP 2.0.1 SignCertificate accepted (csr={fingerprint}).")
        return json.dumps([3, unique_id, {"status": "Accepted"}])

    if action == "Get15118EVCertificate":
        iso_schema = str(payload.get("iso15118SchemaVersion", "urn:iso:15118:2:2013:MsgDef"))
        act = str(payload.get("action", "Install"))
        core.log_ocpp(evse_id, "Get15118EVCertificate", {"action": act, "schema": iso_schema})
        return json.dumps([3, unique_id, {"status": "Accepted", "exiResponse": "ISO15118-CONTRACT-EXI-OK"}])

    if action == "Authorize":
        id_token = payload.get("idToken", {}) if isinstance(payload.get("idToken"), dict) else {}
        token_type = str(id_token.get("type", "ISO14443"))
        token_val = str(id_token.get("idToken", payload.get("idTag", "RFID")))
        core.log_ocpp(evse_id, "Authorize", {"type": token_type, "idToken": token_val})
        return json.dumps([3, unique_id, {"idTokenInfo": {"status": "Accepted"}, "certificateStatus": "Accepted"}])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


async def handle_ocpp_websocket(ws: WebSocket, evse_id: str, core: ControlCoreState) -> None:
    """Accept an OCPP 1.6J / 2.0.1 Charge Point WebSocket connection and process frames."""
    offered = ws.headers.get("sec-websocket-protocol", "")
    subprotocol = "ocpp2.0.1" if "ocpp2.0.1" in offered else ("ocpp1.6" if "ocpp1.6" in offered else None)
    await ws.accept(subprotocol=subprotocol)
    try:
        while True:
            raw = await ws.receive_text()
            reply = process_ocpp_frame(evse_id, raw, core)
            if reply is not None:
                await ws.send_text(reply)
    except WebSocketDisconnect:
        pass
