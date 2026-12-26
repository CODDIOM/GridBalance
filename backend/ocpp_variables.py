"""OCPP 2.0.1 device-model variable management and report ingestion.

The adapter exposes the station variable surface through three WebSocket actions:

* ``GetVariables`` validates ``getVariableData`` batches (1..32 component/variable pairs)
  and returns ``Accepted`` with live values or granular ``UnknownComponent`` /
  ``UnknownVariable`` statuses.
* ``SetVariables`` validates ``setVariableData`` batches (1..16 entries), enforces the
  IEC 61851-1 ``6..32 A`` envelope for ``MaxCurrentA``, writable type/range rules for
  ``Phases``, ``AssignedPhase``, ``V2GEnabled`` and ``TargetSoCPct``, rejects read-only
  variables and applies accepted updates to the live EVSE state plus bounded overrides.
* ``NotifyReport`` validates ``requestId``/``seqNo``/``reportData``, stores a bounded
  5-report history per EVSE and exposes a ``device_variables`` summary in the OCPP 2.0.1
  device model.
"""

from __future__ import annotations

import json
import math
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

VARIABLE_ACTIONS = ("GetVariables", "SetVariables", "NotifyReport")
MAX_GET_BATCH = 32
MAX_SET_BATCH = 16
MAX_REPORT_ITEMS = 64
MAX_REPORT_HISTORY = 5
MAX_NAME_LEN = 64
MAX_VALUE_LEN = 64
MAX_ID = 2_147_483_647

VAR_SPECS: dict[str, dict[str, dict[str, Any]]] = {
    "SmartChargingCtrlr": {
        "MaxCurrentA": {"type": "float", "writable": True, "min": 6.0, "max": 32.0},
        "ChargingRateUnit": {"type": "string", "writable": False, "allowed": ("A",)},
    },
    "EVSE": {
        "Phases": {"type": "int", "writable": True, "allowed": (1, 3)},
        "AssignedPhase": {"type": "string", "writable": True, "allowed": ("L1", "L2", "L3")},
        "V2GEnabled": {"type": "bool", "writable": True},
        "SoCPct": {"type": "float", "writable": False, "min": 0.0, "max": 100.0},
        "TargetSoCPct": {"type": "float", "writable": True, "min": 10.0, "max": 100.0},
        "ConnectedVehicle": {"type": "bool", "writable": False},
    },
}
_WRITABLE = tuple(
    sorted(
        variable
        for variables in VAR_SPECS.values()
        for variable, spec in variables.items()
        if spec["writable"]
    )
)
_READ_ONLY = tuple(
    sorted(
        variable
        for variables in VAR_SPECS.values()
        for variable, spec in variables.items()
        if not spec["writable"]
    )
)
_STORES: weakref.WeakKeyDictionary[object, "VariableStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError):
        return None


def _safe_name(raw: Any, label: str) -> tuple[str | None, str]:
    if not isinstance(raw, dict):
        return None, f"{label} must be an object"
    name = raw.get("name")
    if not isinstance(name, str):
        return None, f"{label}.name must be a string"
    text = name.strip()
    if not text or len(text) > MAX_NAME_LEN:
        return None, f"{label}.name must be 1-{MAX_NAME_LEN} characters"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return None, f"{label}.name contains control characters"
    return text, ""


def _pair(item: Any) -> tuple[str | None, str | None, str]:
    if not isinstance(item, dict):
        return None, None, "entry must be an object"
    component, component_error = _safe_name(item.get("component"), "component")
    if component is None:
        return None, None, component_error
    variable, variable_error = _safe_name(item.get("variable"), "variable")
    if variable is None:
        return None, None, variable_error
    return component, variable, ""


def _format_value(spec: dict[str, Any], value: Any) -> str:
    if spec["type"] == "bool":
        return "true" if value else "false"
    if spec["type"] == "int":
        return str(int(value))
    if spec["type"] == "float":
        return f"{float(value):.1f}"
    return str(value)


def _get_live(ev: Any, variable: str) -> str | None:
    if ev is None:
        defaults = {
            "MaxCurrentA": "32.0",
            "ChargingRateUnit": "A",
            "Phases": "3",
            "AssignedPhase": "L1",
            "V2GEnabled": "false",
            "SoCPct": "0.0",
            "TargetSoCPct": "80.0",
            "ConnectedVehicle": "false",
        }
        return defaults.get(variable)
    if variable == "MaxCurrentA":
        return f"{ev.allocated_limit_a:.1f}"
    if variable == "ChargingRateUnit":
        return "A"
    if variable == "Phases":
        return str(int(ev.phases))
    if variable == "AssignedPhase":
        return str(ev.assigned_phase)
    if variable == "V2GEnabled":
        return "true" if ev.v2g_enabled else "false"
    if variable == "SoCPct":
        return f"{ev.soc_pct:.1f}"
    if variable == "TargetSoCPct":
        return f"{ev.target_soc_pct:.1f}"
    if variable == "ConnectedVehicle":
        return "true" if ev.connected_vehicle else "false"
    return None


def _parse_set_value(spec: dict[str, Any], raw: Any) -> tuple[Any, str]:
    if not isinstance(raw, str):
        return None, "attributeValue must be a string"
    text = raw.strip()
    if not text or len(text) > MAX_VALUE_LEN:
        return None, f"attributeValue must be 1-{MAX_VALUE_LEN} characters"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return None, "attributeValue contains control characters"
    kind = spec["type"]
    if kind == "bool":
        lowered = text.lower()
        if lowered not in ("true", "false"):
            return None, "value must be true or false"
        return lowered == "true", ""
    if kind == "int":
        try:
            value_int = int(text)
        except ValueError:
            return None, "value must be an integer"
        if "allowed" in spec and value_int not in spec["allowed"]:
            return None, f"value must be one of {spec['allowed']}"
        return value_int, ""
    if kind == "float":
        try:
            value_float = float(text)
        except ValueError:
            return None, "value must be numeric"
        if not math.isfinite(value_float):
            return None, "value must be finite"
        if not spec["min"] <= value_float <= spec["max"]:
            return None, f"value must be between {spec['min']} and {spec['max']}"
        return round(value_float, 1), ""
    if "allowed" in spec and text not in spec["allowed"]:
        return None, f"value must be one of {spec['allowed']}"
    return text, ""


def _apply_live(ev: Any, variable: str, value: Any) -> None:
    if ev is None:
        return
    if variable == "MaxCurrentA":
        ev.allocated_limit_a = float(value)
    elif variable == "Phases":
        ev.phases = int(value)
    elif variable == "AssignedPhase":
        ev.assigned_phase = str(value)
    elif variable == "V2GEnabled":
        ev.v2g_enabled = bool(value)
    elif variable == "TargetSoCPct":
        ev.target_soc_pct = float(value)


def _validate_batch(payload: Any, key: str, limit: int) -> tuple[list[Any] | None, str]:
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    batch = payload.get(key)
    if not isinstance(batch, list) or not batch or len(batch) > limit:
        return None, f"{key} must be a non-empty list of at most {limit} entries"
    return batch, ""


class VariableStore:
    """Bounded per-EVSE variable overrides and NotifyReport history."""

    def __init__(self) -> None:
        self._overrides: dict[str, dict[str, str]] = {}
        self._reports: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def get_variables(self, evse_id: str, ev: Any, payload: Any) -> tuple[bool, str, list[dict[str, Any]]]:
        batch, error = _validate_batch(payload, "getVariableData", MAX_GET_BATCH)
        if batch is None:
            return False, error, []
        parsed: list[tuple[dict[str, Any], str, str]] = []
        for item in batch:
            component, variable, item_error = _pair(item)
            if component is None or variable is None:
                return False, item_error, []
            parsed.append((item, component, variable))
        results: list[dict[str, Any]] = []
        for item, component, variable in parsed:
            variable_specs = VAR_SPECS.get(component)
            variable_obj = {"name": variable}
            component_obj = {"name": component}
            if variable_specs is None:
                results.append(
                    {"attributeStatus": "UnknownComponent", "component": component_obj, "variable": variable_obj}
                )
                continue
            spec = variable_specs.get(variable)
            if spec is None:
                results.append(
                    {"attributeStatus": "UnknownVariable", "component": component_obj, "variable": variable_obj}
                )
                continue
            status = "Accepted"
            live = _get_live(ev, variable)
            if live is None:
                results.append(
                    {"attributeStatus": "UnknownVariable", "component": component_obj, "variable": variable_obj}
                )
                continue
            with self._lock:
                override = self._overrides.get(evse_id, {}).get(variable)
            if override is not None and spec["writable"]:
                live = override
            result: dict[str, Any] = {
                "attributeStatus": status,
                "component": component_obj,
                "variable": variable_obj,
                "attributeValue": live,
            }
            if isinstance(item.get("attributeType"), str):
                attr_type = item["attributeType"].strip()
                if attr_type in ("Actual", "Target", "MinSet", "MaxSet"):
                    result["attributeType"] = attr_type
            results.append(result)
        return True, "", results

    def set_variables(
        self,
        evse_id: str,
        ev: Any,
        payload: Any,
    ) -> tuple[bool, str, list[dict[str, Any]], int]:
        batch, error = _validate_batch(payload, "setVariableData", MAX_SET_BATCH)
        if batch is None:
            return False, error, [], 0
        parsed: list[tuple[dict[str, Any], str, str]] = []
        for item in batch:
            component, variable, item_error = _pair(item)
            if component is None or variable is None:
                return False, item_error, [], 0
            parsed.append((item, component, variable))
        results: list[dict[str, Any]] = []
        accepted = 0
        with self._lock:
            for item, component, variable in parsed:
                component_obj = {"name": component}
                variable_obj = {"name": variable}
                variable_specs = VAR_SPECS.get(component)
                if variable_specs is None:
                    status = "UnknownComponent"
                else:
                    spec = variable_specs.get(variable)
                    if spec is None:
                        status = "UnknownVariable"
                    elif not spec["writable"]:
                        status = "Rejected"
                    else:
                        value, value_error = _parse_set_value(spec, item.get("attributeValue"))
                        if value_error:
                            status = "Rejected"
                        else:
                            status = "Accepted"
                            accepted += 1
                            _apply_live(ev, variable, value)
                            overrides = self._overrides.setdefault(evse_id, {})
                            overrides[variable] = _format_value(spec, value)
                results.append(
                    {"attributeStatus": status, "component": component_obj, "variable": variable_obj}
                )
        return True, "", results, accepted

    def record_report(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return False, "payload must be an object", None
        request_id = payload.get("requestId")
        if isinstance(request_id, bool) or not isinstance(request_id, int) or not 0 <= request_id <= MAX_ID:
            return False, "requestId must be a non-negative integer", None
        seq_no = payload.get("seqNo")
        if isinstance(seq_no, bool) or not isinstance(seq_no, int) or not 0 <= seq_no <= MAX_ID:
            return False, "seqNo must be a non-negative integer", None
        generated_at = payload.get("generatedAt")
        generated_iso: str | None = None
        if generated_at is not None:
            parsed = _parse_iso(generated_at)
            if parsed is None:
                return False, "generatedAt must be an ISO-8601 timestamp", None
            generated_iso = _iso(parsed)
        raw_data = payload.get("reportData", [])
        if not isinstance(raw_data, list) or len(raw_data) > MAX_REPORT_ITEMS:
            return False, f"reportData must be a list of at most {MAX_REPORT_ITEMS} entries", None
        variables: list[dict[str, Any]] = []
        for item in raw_data:
            component, variable, item_error = _pair(item)
            if component is None or variable is None:
                return False, item_error, None
            raw_attrs = item.get("variableAttribute", [])
            if not isinstance(raw_attrs, list) or len(raw_attrs) > 8:
                return False, "variableAttribute must be a list of at most 8 entries", None
            for attr in raw_attrs:
                if not isinstance(attr, dict):
                    return False, "variableAttribute entries must be objects", None
            variables.append({"component": component, "variable": variable, "attributeCount": len(raw_attrs)})
        record = {
            "requestId": request_id,
            "seqNo": seq_no,
            "generatedAt": generated_iso,
            "receivedAt": _iso(now),
            "variableCount": len(variables),
            "variables": variables,
        }
        with self._lock:
            reports = self._reports.setdefault(evse_id, [])
            reports.append(record)
            if len(reports) > MAX_REPORT_HISTORY:
                del reports[: len(reports) - MAX_REPORT_HISTORY]
        return True, "", record

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            reports = list(self._reports.get(evse_id, []))
            overrides = dict(self._overrides.get(evse_id, {}))
        return {
            "reportCount": len(reports),
            "lastReport": dict(reports[-1]) if reports else None,
            "overrides": overrides,
            "writable": list(_WRITABLE),
            "readOnly": list(_READ_ONLY),
        }


def handle_variable_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP variable action and return a serialized CALLRESULT/CALLERROR."""
    store = get_variable_store(core)
    ev = core.evses.get(evse_id)
    if action == "GetVariables":
        ok, error, results = store.get_variables(evse_id, ev, payload)
        if not ok:
            core.log_ocpp(evse_id, "GetVariables", {"status": "Rejected", "reason": error})
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 GetVariables rejected ({error}).")
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        accepted = sum(1 for item in results if item["attributeStatus"] == "Accepted")
        core.log_ocpp(evse_id, "GetVariables", {"status": "Accepted", "count": len(results), "accepted": accepted})
        return json.dumps([3, unique_id, {"getVariableResult": results}])

    if action == "SetVariables":
        ok, error, results, accepted = store.set_variables(evse_id, ev, payload)
        if not ok:
            core.log_ocpp(evse_id, "SetVariables", {"status": "Rejected", "reason": error})
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 SetVariables rejected ({error}).")
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        rejected = len(results) - accepted
        core.log_ocpp(
            evse_id,
            "SetVariables",
            {"status": "Accepted", "accepted": accepted, "rejected": rejected, "results": results},
        )
        level = "info" if accepted else "warning"
        core.add_alert(
            level,
            evse_id,
            f"OCPP 2.0.1 SetVariables applied ({accepted} accepted, {rejected} rejected).",
        )
        return json.dumps([3, unique_id, {"setVariableResult": results}])

    if action == "NotifyReport":
        ok, error, record = store.record_report(evse_id, payload)
        if not ok or record is None:
            core.log_ocpp(evse_id, "NotifyReport", {"status": "Rejected", "reason": error})
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 NotifyReport rejected ({error}).")
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        core.log_ocpp(
            evse_id,
            "NotifyReport",
            {
                "status": "Accepted",
                "requestId": record["requestId"],
                "seqNo": record["seqNo"],
                "variableCount": record["variableCount"],
            },
        )
        core.add_alert(
            "info",
            evse_id,
            f"OCPP 2.0.1 NotifyReport received (request {record['requestId']}, "
            f"{record['variableCount']} variables).",
        )
        return json.dumps([3, unique_id, {}])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


def get_variable_store(core: Any) -> VariableStore:
    """Return the per-core variable store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = VariableStore()
            _STORES[core] = store
        return store
