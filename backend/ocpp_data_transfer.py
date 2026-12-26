"""OCPP 2.0.1 vendor-specific DataTransfer dispatch.

The adapter accepts ``DataTransfer`` over the Charge Point WebSocket:

* Payload schema: required ``vendorId`` (1–255 control-free characters), optional
  ``messageId`` (1–50 control-free characters) and optional ``data`` string (≤512
  control-free characters). Malformed payloads return ``FormationViolation`` CALLERRORs
  without mutating state or history.
* Only the ``GridBalance`` vendor is supported. Unknown vendors return
  ``UnknownVendorId``; unknown or missing messages return ``UnknownMessageId``.
* Supported messages: ``Ping`` (echoes ``pong``), ``GetStatus`` (live EVSE state JSON)
  and ``V2GDispatch`` (validates JSON ``enabled``/``amps`` and applies V2G settings
  within the 6.0–16.0 A discharge bounds, sending the simulator action).
* Each EVSE keeps a bounded 50-entry transfer history with monotonic sequences; ``summary``
  feeds the OCPP 2.0.1 device model with ``count``, ``accepted``, ``last`` and
  newest-first ``history``.
"""

from __future__ import annotations

import json
import math
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

DATA_TRANSFER_ACTIONS = ("DataTransfer",)
SUPPORTED_VENDOR = "GridBalance"
SUPPORTED_MESSAGES = ("Ping", "GetStatus", "V2GDispatch")
MAX_HISTORY_PER_EVSE = 50
MAX_VENDOR_LEN = 255
MAX_MESSAGE_LEN = 50
MAX_DATA_LEN = 512
MIN_V2G_AMPS = 6.0
MAX_V2G_AMPS = 16.0
DEFAULT_V2G_AMPS = 10.0
_STORES: weakref.WeakKeyDictionary[object, "DataTransferStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _has_control(text: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _safe_text(raw: Any, max_len: int) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > max_len or _has_control(text):
        return None
    return text


def _validate_payload(payload: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    vendor = _safe_text(payload.get("vendorId"), MAX_VENDOR_LEN)
    if vendor is None:
        return None, f"vendorId must be 1-{MAX_VENDOR_LEN} safe characters"
    message_id: str | None = None
    if payload.get("messageId") is not None:
        message_id = _safe_text(payload.get("messageId"), MAX_MESSAGE_LEN)
        if message_id is None:
            return None, f"messageId must be 1-{MAX_MESSAGE_LEN} safe characters"
    data: str | None = None
    if payload.get("data") is not None:
        raw_data = payload.get("data")
        if not isinstance(raw_data, str) or len(raw_data) > MAX_DATA_LEN or _has_control(raw_data):
            return None, f"data must be a 0-{MAX_DATA_LEN} character control-free string"
        data = raw_data
    return {"vendorId": vendor, "messageId": message_id, "data": data}, ""


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "sequence": record["sequence"],
        "vendorId": record["vendorId"],
        "messageId": record["messageId"],
        "status": record["status"],
        "timestamp": record["timestamp"],
    }


def _parse_v2g_data(raw: str | None) -> tuple[dict[str, Any] | None, str]:
    if raw is None:
        return None, "V2GDispatch requires JSON data"
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return None, "V2GDispatch data must be a JSON object"
    if not isinstance(parsed, dict):
        return None, "V2GDispatch data must be a JSON object"
    enabled = parsed.get("enabled", True)
    if not isinstance(enabled, bool):
        return None, "V2GDispatch enabled must be a boolean"
    if not enabled:
        return {"enabled": False, "amps": 0.0}, ""
    raw_amps = parsed.get("amps", DEFAULT_V2G_AMPS)
    if isinstance(raw_amps, bool) or not isinstance(raw_amps, (int, float)):
        return None, f"V2GDispatch amps must be between {MIN_V2G_AMPS} and {MAX_V2G_AMPS}"
    amps = float(raw_amps)
    if not math.isfinite(amps) or amps < MIN_V2G_AMPS or amps > MAX_V2G_AMPS:
        return None, f"V2GDispatch amps must be between {MIN_V2G_AMPS} and {MAX_V2G_AMPS}"
    return {"enabled": True, "amps": round(amps, 1)}, ""


def _dispatch_message(
    core: Any,
    evse_id: str,
    message_id: str,
    raw_data: str | None,
) -> tuple[str, str | None, str]:
    if message_id == "Ping":
        return "Accepted", "pong", ""
    ev = core.evses.get(evse_id)
    if ev is None:
        return "Rejected", None, "unknown EVSE"
    if message_id == "GetStatus":
        status = {
            "connected_vehicle": ev.connected_vehicle,
            "current_a": round(ev.current_a, 1),
            "v2g_enabled": ev.v2g_enabled,
            "v2g_discharge_a": round(ev.v2g_discharge_a, 1),
        }
        return "Accepted", json.dumps(status), ""
    settings, reason = _parse_v2g_data(raw_data)
    if settings is None:
        return "Rejected", None, reason
    enabled = bool(settings["enabled"])
    amps = float(settings["amps"])
    ev.v2g_enabled = enabled
    ev.v2g_discharge_a = amps
    core._send_sim_action(
        {"type": "set_v2g", "evse_id": evse_id, "v2g_enabled": enabled, "v2g_discharge_a": amps}
    )
    reply = json.dumps({"v2g_enabled": enabled, "v2g_discharge_a": amps})
    return "Accepted", reply, ""


class DataTransferStore:
    """Per-EVSE bounded DataTransfer history."""

    def __init__(self) -> None:
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._sequences: dict[str, int] = {}
        self._lock = threading.RLock()

    def record(
        self,
        evse_id: str,
        fields: dict[str, Any],
        status: str,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            sequence = self._sequences.get(evse_id, 0) + 1
            self._sequences[evse_id] = sequence
            record = {
                "sequence": sequence,
                "vendorId": fields["vendorId"],
                "messageId": fields.get("messageId"),
                "status": status,
                "timestamp": _iso(now),
            }
            history = self._history.setdefault(evse_id, [])
            history.append(record)
            if len(history) > MAX_HISTORY_PER_EVSE:
                del history[: len(history) - MAX_HISTORY_PER_EVSE]
            return _public(record)

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            history = [_public(record) for record in self._history.get(evse_id, [])]
        return {
            "count": len(history),
            "accepted": sum(1 for record in history if record["status"] == "Accepted"),
            "last": history[-1] if history else None,
            "history": list(reversed(history)),
        }


def handle_data_transfer_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP DataTransfer action and return a serialized CALLRESULT/CALLERROR."""
    if action != "DataTransfer":
        return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])
    store = get_data_transfer_store(core)
    fields, reason = _validate_payload(payload)
    if fields is None:
        core.log_ocpp(evse_id, "DataTransfer", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 DataTransfer rejected ({reason}).")
        return json.dumps([4, unique_id, "FormationViolation", reason, {}])
    vendor = fields["vendorId"]
    message_id = fields["messageId"]
    reply_data: str | None = None
    reason = ""
    if vendor != SUPPORTED_VENDOR:
        status = "UnknownVendorId"
        alert_message = f"OCPP 2.0.1 DataTransfer rejected (unknown vendor {vendor})."
    elif message_id not in SUPPORTED_MESSAGES:
        status = "UnknownMessageId"
        alert_message = (
            f"OCPP 2.0.1 DataTransfer rejected (unknown message {message_id or '-'} for vendor {vendor})."
        )
    else:
        assert message_id is not None
        status, reply_data, reason = _dispatch_message(core, evse_id, message_id, fields["data"])
        if status == "Accepted":
            alert_message = f"OCPP 2.0.1 DataTransfer accepted (vendor {vendor}, message {message_id})."
        else:
            alert_message = f"OCPP 2.0.1 DataTransfer rejected ({reason})."
    record = store.record(evse_id, fields, status)
    core.last_commands[evse_id] = {
        "action": "DataTransfer",
        "vendorId": vendor,
        "messageId": message_id,
    }
    log_payload: dict[str, Any] = {
        "status": status,
        "sequence": record["sequence"],
        "vendorId": vendor,
        "messageId": message_id,
    }
    if reason:
        log_payload["reason"] = reason
    core.log_ocpp(evse_id, "DataTransfer", log_payload)
    alert_level = "info" if status == "Accepted" else "warning"
    core.add_alert(alert_level, evse_id, alert_message)
    response: dict[str, Any] = {"status": status}
    if reply_data is not None:
        response["data"] = reply_data
    return json.dumps([3, unique_id, response])


def get_data_transfer_store(core: Any) -> DataTransferStore:
    """Return the per-core DataTransfer store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = DataTransferStore()
            _STORES[core] = store
        return store
