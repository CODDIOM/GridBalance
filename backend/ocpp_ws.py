"""Lightweight OCPP 1.6J WebSocket Charge Point Adapter for GridBalance-IoT."""

from __future__ import annotations

import base64
import json
import threading
import time
import weakref
from typing import TYPE_CHECKING

from fastapi import WebSocket, WebSocketDisconnect

from backend.ocpp_auth import extract_id_token, get_auth_store
from backend.ocpp_security import (
    ReplayGuard,
    issue_certificate,
    require_signed_frames,
    validate_csr,
    verify_certificate,
    verify_frame_signature,
)
from backend.ocpp_smart_charging import ProfileStore, profile_cap_a, validate_charging_profile
from shared.config import three_phase_kw
from shared.models import EVSEStatus, utc_now_iso

if TYPE_CHECKING:
    from backend.control_core import ControlCoreState

_GUARDS: weakref.WeakKeyDictionary[object, ReplayGuard] = weakref.WeakKeyDictionary()
_PROFILES: weakref.WeakKeyDictionary[object, ProfileStore] = weakref.WeakKeyDictionary()
_GUARDS_LOCK = threading.Lock()


def _replay_guard(core: ControlCoreState) -> ReplayGuard:
    with _GUARDS_LOCK:
        guard = _GUARDS.get(core)
        if guard is None:
            guard = ReplayGuard()
            _GUARDS[core] = guard
        return guard


def _profile_store(core: ControlCoreState) -> ProfileStore:
    with _GUARDS_LOCK:
        store = _PROFILES.get(core)
        if store is None:
            store = ProfileStore()
            _PROFILES[core] = store
        return store


def _sync_profile_cap(core: ControlCoreState, evse_id: str) -> None:
    if evse_id in core.evses:
        core.evses[evse_id].profile_cap_a = profile_cap_a(_profile_store(core), evse_id)


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None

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
    security = frame[4] if len(frame) >= 5 and isinstance(frame[4], dict) else None
    now_iso = utc_now_iso()

    guard = _replay_guard(core)
    if not guard.accept(evse_id, f"uid:{unique_id}"):
        core.add_alert("warning", evse_id, f"OCPP replay blocked: duplicate uniqueId {unique_id}.")
        return json.dumps([4, unique_id, "SecurityError", "Duplicate uniqueId rejected", {}])
    if security is not None:
        signed_ok, signed_detail = verify_frame_signature(unique_id, action, payload, security)
        if not signed_ok:
            core.add_alert("warning", evse_id, f"OCPP signature rejected ({signed_detail}).")
            return json.dumps([4, unique_id, "SecurityError", signed_detail, {}])
        nonce = str(security.get("nonce", ""))
        if not guard.accept(evse_id, f"nonce:{nonce}"):
            core.add_alert("warning", evse_id, f"OCPP replay blocked: duplicate nonce {nonce}.")
            return json.dumps([4, unique_id, "SecurityError", "Replayed nonce rejected", {}])
    elif require_signed_frames():
        core.add_alert("warning", evse_id, "OCPP signature missing on signed-only profile.")
        return json.dumps([4, unique_id, "SecurityError", "Signed frame required", {}])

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
        token, token_type = extract_id_token(payload)
        token_info: dict[str, str] | None = None
        if token:
            auth_store = get_auth_store(core)
            auth_status, _entry = auth_store.authorize(token, token_type)
            auth_store.record_authorization(evse_id, token, auth_status)
            token_info = {"status": auth_status}
            if event_type == "Started" and auth_status != "Accepted":
                core.add_alert("warning", evse_id, f"OCPP authorization rejected ({auth_status}) for {token}.")
                core.log_ocpp(evse_id, f"TransactionEvent:{event_type}", {**payload, "authorizationStatus": auth_status})
                return json.dumps([3, unique_id, {"totalCost": 0.0, "chargingPriority": 0, "idTokenInfo": token_info}])
        if event_type == "Started":
            core._send_sim_action({"type": "plug", "evse_id": evse_id})
        elif event_type == "Ended":
            core._send_sim_action({"type": "unplug", "evse_id": evse_id})
        core.log_ocpp(evse_id, f"TransactionEvent:{event_type}", payload)
        response: dict[str, object] = {"totalCost": 0.0, "chargingPriority": 0}
        if token_info is not None:
            response["idTokenInfo"] = token_info
        return json.dumps([3, unique_id, response])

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
        csr = payload.get("csr", "")
        cert_type = str(payload.get("certificateType", "ChargingStationCertificate"))
        valid, reason = validate_csr(csr)
        if not valid:
            core.log_ocpp(evse_id, "SignCertificate", {"certificateType": cert_type, "status": "Rejected", "reason": reason})
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 SignCertificate rejected ({reason}).")
            return json.dumps([3, unique_id, {"status": "Rejected"}])
        cert = issue_certificate(evse_id, csr, cert_type)
        core.log_ocpp(
            evse_id,
            "SignCertificate",
            {"certificateType": cert_type, "csrSha256": cert["csrSha256"][:16], "serial": cert["serial"], "status": "Accepted"},
        )
        core.add_alert("info", evse_id, f"OCPP 2.0.1 SignCertificate accepted (csr={cert['csrSha256'][:16]}).")
        return json.dumps([3, unique_id, {"status": "Accepted", "certificate": json.dumps(cert, sort_keys=True, separators=(",", ":"))}])

    if action == "Get15118EVCertificate":
        iso_schema = str(payload.get("iso15118SchemaVersion", "urn:iso:15118:2:2013:MsgDef"))
        act = str(payload.get("action", "Install"))
        csr_src = str(payload.get("exiRequest", "") or f"contract-{evse_id}")
        contract_cert = issue_certificate(evse_id, csr_src, "ContractCertificate")
        bundle = {"status": "Accepted", "schema": iso_schema, "action": act, "certificate": contract_cert}
        exi_response = base64.b64encode(json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode("utf-8")).decode("ascii")
        core.log_ocpp(evse_id, "Get15118EVCertificate", {"action": act, "schema": iso_schema, "serial": contract_cert["serial"]})
        return json.dumps([3, unique_id, {"status": "Accepted", "exiResponse": exi_response}])

    if action == "GetCertificateStatus":
        valid_cert = False
        raw_cert = payload.get("certificate")
        if isinstance(raw_cert, str) and raw_cert:
            try:
                valid_cert = verify_certificate(json.loads(raw_cert))
            except (json.JSONDecodeError, TypeError, ValueError):
                valid_cert = False
        cert_status = "Good" if valid_cert else "Unknown"
        ocsp_result = base64.b64encode(json.dumps({"certificateStatus": cert_status}).encode("utf-8")).decode("ascii")
        core.log_ocpp(evse_id, "GetCertificateStatus", {"certificateStatus": cert_status})
        return json.dumps([3, unique_id, {"status": "Accepted", "ocspResult": ocsp_result}])

    if action == "SetChargingProfile":
        connector_id = _optional_int(payload.get("connectorId", payload.get("evseId", 1)))
        raw_profile = payload.get("csChargingProfiles") if isinstance(payload.get("csChargingProfiles"), dict) else payload.get("chargingProfile")
        ok, reason, profile = validate_charging_profile(raw_profile, 1 if connector_id is None else max(0, connector_id))
        if not ok or profile is None:
            core.log_ocpp(evse_id, "SetChargingProfile", {"status": "Rejected", "reason": reason})
            return json.dumps([3, unique_id, {"status": "Rejected"}])
        store = _profile_store(core)
        stored, store_err = store.set(evse_id, profile)
        if not stored:
            core.log_ocpp(evse_id, "SetChargingProfile", {"status": "Rejected", "reason": store_err})
            return json.dumps([3, unique_id, {"status": "Rejected"}])
        _sync_profile_cap(core, evse_id)
        active_cap, _ = store.active(evse_id)
        core.log_ocpp(
            evse_id,
            "SetChargingProfile",
            {
                "profileId": profile["chargingProfileId"],
                "stackLevel": profile["stackLevel"],
                "purpose": profile["chargingProfilePurpose"],
                "connectorId": profile["connectorId"],
                "limitA": profile["periods"][0]["limit_a"],
                "status": "Accepted",
            },
        )
        if active_cap is not None:
            core.add_alert("info", evse_id, f"OCPP 2.0.1 SetChargingProfile accepted (limit {active_cap:.1f} A, stack {profile['stackLevel']}).")
        return json.dumps([3, unique_id, {"status": "Accepted"}])

    if action == "ClearChargingProfile":
        store = _profile_store(core)
        removed = store.clear(
            evse_id,
            profile_id=_optional_int(payload.get("chargingProfileId", payload.get("id"))),
            connector_id=_optional_int(payload.get("connectorId")),
            purpose=str(payload["chargingProfilePurpose"]) if payload.get("chargingProfilePurpose") is not None else None,
            stack_level=_optional_int(payload.get("stackLevel")),
        )
        _sync_profile_cap(core, evse_id)
        status = "Accepted" if removed else "Unknown"
        core.log_ocpp(evse_id, "ClearChargingProfile", {"removed": len(removed), "status": status})
        return json.dumps([3, unique_id, {"status": status}])

    if action == "GetChargingProfiles":
        profiles_out = _profile_store(core).profiles(evse_id)
        core.log_ocpp(evse_id, "GetChargingProfiles", {"count": len(profiles_out)})
        return json.dumps(
            [3, unique_id, {"status": "Accepted" if profiles_out else "NoProfiles", "chargingProfiles": profiles_out}]
        )

    if action == "GetCompositeSchedule":
        connector_id = _optional_int(payload.get("connectorId")) or 0
        duration_raw = _optional_int(payload.get("duration"))
        duration = 3600 if duration_raw is None else max(1, min(86400, duration_raw))
        schedule = _profile_store(core).composite(evse_id, connector_id=connector_id, duration_s=duration)
        core.log_ocpp(
            evse_id,
            "GetCompositeSchedule",
            {"connectorId": connector_id, "duration": duration, "periods": len(schedule["chargingSchedule"]["chargingSchedulePeriod"])},
        )
        return json.dumps([3, unique_id, {"status": "Accepted", **schedule}])

    if action == "SendLocalList":
        auth_store = get_auth_store(core)
        status, detail = auth_store.send_local_list(payload)
        core.log_ocpp(evse_id, "SendLocalList", {"status": status, **detail})
        return json.dumps([3, unique_id, {"status": status}])

    if action == "GetLocalListVersion":
        version = get_auth_store(core).version
        core.log_ocpp(evse_id, "GetLocalListVersion", {"version": version})
        return json.dumps([3, unique_id, {"version": version, "listVersion": version}])

    if action == "Authorize":
        token, token_type = extract_id_token(payload)
        auth_store = get_auth_store(core)
        now_ts = time.time()
        auth_status, entry = auth_store.authorize(token, token_type, now_ts=now_ts)
        if not token:
            auth_status = "Invalid"
        auth_store.record_authorization(evse_id, token, auth_status, now_ts=now_ts)
        core.log_ocpp(evse_id, "Authorize", {"type": token_type, "idToken": token, "status": auth_status})
        if auth_status != "Accepted":
            core.add_alert("warning", evse_id, f"OCPP authorization rejected ({auth_status}) for {token or 'empty'}.")
        info: dict[str, str] = {"status": auth_status}
        if entry and isinstance(entry.get("expiresAt"), str):
            info["cacheExpiryDateTime"] = entry["expiresAt"]
        return json.dumps([3, unique_id, {"idTokenInfo": info, "certificateStatus": "Accepted"}])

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
