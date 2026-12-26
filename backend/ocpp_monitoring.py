"""OCPP 2.0.1 variable monitoring and threshold alerting.

The adapter exposes the station monitoring surface as incoming OCPP actions:

* ``SetVariableMonitoring`` validates monitor batches (component, known variable, supported
  type, severity 0..9, finite values, per-EVSE capacity) and returns one
  ``setMonitoringResult`` per spec (``Accepted`` / ``Duplicate`` / ``Rejected`` / ``UnknownComponent`` /
  ``UnknownVariable`` / ``UnsupportedMonitorType``).
* ``ClearVariableMonitoring`` removes monitors by id (``Accepted`` / ``NotFound`` / ``Rejected``).
* ``GetMonitoringReport`` lists monitors filtered by ``monitoringCriteria`` and
  ``componentVariable``; empty result returns ``EmptyResultSet``.
* Monitors are evaluated against telemetry with a per-monitor alert cooldown across
  ``UpperThreshold`` / ``LowerThreshold`` / ``Delta`` / ``OnChange`` / ``Periodic``.
"""

from __future__ import annotations

import json
import math
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

MONITORING_ACTIONS = ("SetVariableMonitoring", "ClearVariableMonitoring", "GetMonitoringReport")
MONITOR_TYPES = ("UpperThreshold", "LowerThreshold", "Delta", "Periodic", "OnChange")
THRESHOLD_TYPES = ("UpperThreshold", "LowerThreshold", "Delta")
KNOWN_VARIABLES = (
    "CurrentA",
    "MaxCurrentA",
    "ChargingRateUnit",
    "Phases",
    "AssignedPhase",
    "V2GEnabled",
    "SoCPct",
    "TargetSoCPct",
    "ConnectedVehicle",
    "PowerKW",
    "VoltageV",
    "FrequencyHz",
)
MAX_MONITORS_PER_EVSE = 32
MAX_BATCH = 16
MAX_VALUES = 3
MAX_SEVERITY = 9
ALERT_COOLDOWN_S = 30.0
_STORES: weakref.WeakKeyDictionary[object, "MonitoringStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_name(raw: Any) -> str | None:
    if not isinstance(raw, dict):
        return None
    name = raw.get("name")
    if not isinstance(name, str):
        return None
    text = name.strip()
    if not text or len(text) > 64:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return None
    return text


def _parse_values(raw: Any) -> tuple[list[float] | None, str]:
    if raw is None:
        return [], ""
    if not isinstance(raw, list) or len(raw) > MAX_VALUES:
        return None, f"values must be a list of at most {MAX_VALUES} numbers"
    values: list[float] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return None, "monitor values must be numeric"
        val = float(item)
        if not math.isfinite(val):
            return None, "monitor values must be finite"
        values.append(val)
    return values, ""


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": record["id"],
        "type": record["type"],
        "component": dict(record["component"]),
        "variable": dict(record["variable"]),
        "severity": record["severity"],
        "values": list(record["values"]),
        "constant": record["constant"],
        "periodic": record["periodic"],
        "transaction": record["transaction"],
        "triggered": record["triggered"],
        "triggers": record["triggers"],
        "lastValue": record["lastValue"],
        "lastTriggeredAt": record["lastTriggeredAt"],
        "createdAt": record["createdAt"],
        "updatedAt": record["updatedAt"],
    }


def _result(
    status: str,
    monitor_id: int,
    type_name: str,
    component: dict[str, str],
    variable: dict[str, str],
    severity: int,
) -> dict[str, Any]:
    return {
        "id": monitor_id,
        "status": status,
        "type": type_name,
        "component": component,
        "variable": variable,
        "severity": severity,
    }


class MonitoringStore:
    """Per-EVSE variable monitor table with validation, bounded capacity and evaluation."""

    def __init__(self) -> None:
        self._monitors: dict[str, list[dict[str, Any]]] = {}
        self._next_ids: dict[str, int] = {}
        self._lock = threading.RLock()

    def _records(self, evse_id: str) -> list[dict[str, Any]]:
        return self._monitors.setdefault(evse_id, [])

    def _allocate_id(self, evse_id: str) -> int:
        next_id = self._next_ids.get(evse_id, 1)
        self._next_ids[evse_id] = next_id + 1
        return next_id

    def set_monitoring(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[bool, str, list[dict[str, Any]]]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return False, "payload must be an object", []
        items = payload.get("setMonitoringData")
        if not isinstance(items, list) or not items:
            return False, "setMonitoringData must be a non-empty list", []
        if len(items) > MAX_BATCH:
            return False, f"setMonitoringData exceeds {MAX_BATCH} items", []
        results: list[dict[str, Any]] = []
        with self._lock:
            records = self._records(evse_id)
            for item in items:
                if not isinstance(item, dict):
                    results.append(_result("Rejected", 0, "", {}, {}, 0))
                    continue
                raw_type = item.get("type")
                type_name = raw_type if isinstance(raw_type, str) else ""
                comp_name = _safe_name(item.get("component"))
                var_name = _safe_name(item.get("variable"))
                severity = item.get("severity")
                comp_obj = {"name": comp_name} if comp_name else {}
                var_obj = {"name": var_name} if var_name else {}
                sev_out = severity if isinstance(severity, int) and not isinstance(severity, bool) else 0
                if comp_name is None:
                    results.append(_result("UnknownComponent", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if var_name is None or var_name not in KNOWN_VARIABLES:
                    results.append(_result("UnknownVariable", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if type_name not in MONITOR_TYPES:
                    results.append(_result("UnsupportedMonitorType", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if not isinstance(severity, int) or isinstance(severity, bool) or not (0 <= severity <= MAX_SEVERITY):
                    results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                values, _err = _parse_values(item.get("values"))
                if values is None:
                    results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if type_name in THRESHOLD_TYPES and not values:
                    results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if type_name == "Delta" and values[0] < 0:
                    results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if type_name == "Periodic" and values and values[0] <= 0:
                    results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                raw_periodic = item.get("periodic")
                periodic = raw_periodic if isinstance(raw_periodic, int) and not isinstance(raw_periodic, bool) and raw_periodic > 0 else None
                raw_id = item.get("id")
                if raw_id is not None:
                    if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id <= 0:
                        results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                        continue
                    existing = next((rec for rec in records if rec["id"] == raw_id), None)
                    if existing is None:
                        results.append(_result("Rejected", raw_id, type_name, comp_obj, var_obj, sev_out))
                        continue
                    duplicate = next(
                        (
                            rec
                            for rec in records
                            if rec["id"] != raw_id
                            and rec["component"]["name"] == comp_name
                            and rec["variable"]["name"] == var_name
                            and rec["type"] == type_name
                        ),
                        None,
                    )
                    if duplicate is not None:
                        results.append(_result("Duplicate", raw_id, type_name, comp_obj, var_obj, sev_out))
                        continue
                    existing.update(
                        {
                            "type": type_name,
                            "component": comp_obj,
                            "variable": var_obj,
                            "severity": severity,
                            "values": values,
                            "constant": item.get("constant") is True,
                            "periodic": periodic,
                            "transaction": item.get("transaction") if isinstance(item.get("transaction"), bool) else None,
                            "updatedAt": _iso(now),
                        }
                    )
                    results.append(_result("Accepted", raw_id, type_name, comp_obj, var_obj, severity))
                    continue
                duplicate = next(
                    (
                        rec
                        for rec in records
                        if rec["component"]["name"] == comp_name
                        and rec["variable"]["name"] == var_name
                        and rec["type"] == type_name
                    ),
                    None,
                )
                if duplicate is not None:
                    results.append(_result("Duplicate", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                if len(records) >= MAX_MONITORS_PER_EVSE:
                    results.append(_result("Rejected", 0, type_name, comp_obj, var_obj, sev_out))
                    continue
                monitor_id = self._allocate_id(evse_id)
                records.append(
                    {
                        "id": monitor_id,
                        "type": type_name,
                        "component": comp_obj,
                        "variable": var_obj,
                        "severity": severity,
                        "values": values,
                        "constant": item.get("constant") is True,
                        "periodic": periodic,
                        "transaction": item.get("transaction") if isinstance(item.get("transaction"), bool) else None,
                        "createdAt": _iso(now),
                        "updatedAt": _iso(now),
                        "lastValue": None,
                        "lastAlertAt": None,
                        "lastTriggeredAt": None,
                        "triggers": 0,
                        "triggered": False,
                    }
                )
                results.append(_result("Accepted", monitor_id, type_name, comp_obj, var_obj, severity))
        return True, "", results

    def clear_monitoring(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[bool, str, list[dict[str, Any]]]:
        del now_ts
        if not isinstance(payload, dict):
            return False, "payload must be an object", []
        ids = payload.get("id")
        if not isinstance(ids, list) or not ids or len(ids) > MAX_BATCH:
            return False, f"id must be a non-empty list of at most {MAX_BATCH} monitor ids", []
        results: list[dict[str, Any]] = []
        with self._lock:
            records = self._records(evse_id)
            for raw_id in ids:
                if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id <= 0:
                    out_id = raw_id if isinstance(raw_id, int) and not isinstance(raw_id, bool) else 0
                    results.append({"id": out_id, "status": "Rejected"})
                    continue
                match = next((rec for rec in records if rec["id"] == raw_id), None)
                if match is None:
                    results.append({"id": raw_id, "status": "NotFound"})
                else:
                    records.remove(match)
                    results.append({"id": raw_id, "status": "Accepted"})
        return True, "", results

    def report(
        self,
        evse_id: str,
        payload: Any = None,
        now_ts: float | None = None,
    ) -> tuple[bool, str, dict[str, Any]]:
        del now_ts
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return False, "payload must be an object", {}
        criteria = payload.get("monitoringCriteria")
        type_filter: set[str] | None = None
        if criteria is not None:
            if isinstance(criteria, str):
                criteria = [criteria]
            if (
                not isinstance(criteria, list)
                or not criteria
                or not all(isinstance(item, str) and item in MONITOR_TYPES for item in criteria)
            ):
                return False, "monitoringCriteria filter is invalid", {}
            type_filter = set(criteria)
        patterns: list[tuple[str, str]] | None = None
        raw_filter = payload.get("componentVariable")
        if raw_filter is not None:
            if not isinstance(raw_filter, list) or not raw_filter:
                return False, "componentVariable filter is invalid", {}
            patterns = []
            for entry in raw_filter:
                if not isinstance(entry, dict):
                    return False, "componentVariable filter is invalid", {}
                comp_raw = entry.get("component")
                var_raw = entry.get("variable")
                comp = "*" if comp_raw is None else _safe_name(comp_raw)
                var = "*" if var_raw is None else _safe_name(var_raw)
                if comp is None or var is None:
                    return False, "componentVariable filter is invalid", {}
                patterns.append((comp, var))
        with self._lock:
            records = [_public(record) for record in self._records(evse_id)]
        if type_filter is not None:
            records = [rec for rec in records if rec["type"] in type_filter]
        if patterns is not None:
            records = [
                rec
                for rec in records
                if any(
                    comp in ("*", rec["component"]["name"]) and var in ("*", rec["variable"]["name"])
                    for comp, var in patterns
                )
            ]
        request_id = payload.get("requestId")
        return True, "", {
            "requestId": request_id,
            "monitoringData": records,
            "status": "Accepted" if records else "EmptyResultSet",
        }

    def evaluate(
        self,
        evse_id: str,
        readings: dict[str, Any],
        now_ts: float | None = None,
    ) -> list[dict[str, Any]]:
        now = time.time() if now_ts is None else float(now_ts)
        fired: list[dict[str, Any]] = []
        with self._lock:
            for record in self._records(evse_id):
                variable = record["variable"]["name"]
                if variable not in readings:
                    continue
                raw_value = readings[variable]
                if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
                    continue
                value = float(raw_value)
                if not math.isfinite(value):
                    continue
                mon_type = record["type"]
                values = record["values"]
                last_value = record["lastValue"]
                condition = False
                if mon_type == "UpperThreshold":
                    condition = value > values[0]
                elif mon_type == "LowerThreshold":
                    condition = value < values[0]
                elif mon_type == "Delta":
                    condition = last_value is not None and abs(value - float(last_value)) >= values[0]
                elif mon_type == "OnChange":
                    condition = last_value is not None and value != float(last_value)
                elif mon_type == "Periodic":
                    period = values[0] if values else 60.0
                    last_alert = record["lastAlertAt"]
                    condition = last_alert is None or (now - float(last_alert)) >= period
                record["lastValue"] = value
                record["triggered"] = condition
                if condition:
                    last_alert = record["lastAlertAt"]
                    if last_alert is None or (now - float(last_alert)) >= ALERT_COOLDOWN_S:
                        record["lastAlertAt"] = now
                        record["lastTriggeredAt"] = _iso(now)
                        record["triggers"] = int(record["triggers"]) + 1
                        fired.append(_public(record))
        return fired

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        del now_ts
        with self._lock:
            records = [_public(record) for record in self._records(evse_id)]
        return {
            "count": len(records),
            "triggered": sum(1 for rec in records if rec["triggered"]),
            "monitors": records,
        }


def evaluate_monitors(
    core: Any,
    evse_id: str,
    readings: dict[str, Any],
    now_ts: float | None = None,
) -> list[dict[str, Any]]:
    """Evaluate monitors for an EVSE and raise localized alerts for newly fired breaches."""
    fired = get_monitoring_store(core).evaluate(evse_id, readings, now_ts=now_ts)
    for record in fired:
        core.add_alert(
            "warning",
            evse_id,
            f"OCPP 2.0.1 monitor {record['id']} triggered: {record['variable']['name']} "
            f"{float(record['lastValue']):.2f} ({record['type']}).",
        )
    return fired


def handle_monitoring_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: dict[str, Any],
    core: Any,
) -> str:
    """Process an OCPP monitoring action and return a serialized CALLRESULT/CALLERROR."""
    store = get_monitoring_store(core)
    if action == "SetVariableMonitoring":
        ok, error, results = store.set_monitoring(evse_id, payload)
        if not ok:
            core.log_ocpp(evse_id, "SetVariableMonitoring", {"status": "Rejected", "reason": error})
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 SetVariableMonitoring rejected ({error}).")
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        accepted = sum(1 for item in results if item["status"] == "Accepted")
        core.log_ocpp(
            evse_id,
            "SetVariableMonitoring",
            {
                "accepted": accepted,
                "total": len(results),
                "results": [{"id": item["id"], "status": item["status"]} for item in results],
            },
        )
        if accepted > 0:
            core.add_alert("info", evse_id, f"OCPP 2.0.1 SetVariableMonitoring accepted ({accepted} monitors).")
        else:
            first_status = next((str(item["status"]) for item in results if item.get("status")), "Rejected")
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 SetVariableMonitoring rejected ({first_status}).")
        return json.dumps([3, unique_id, {"setMonitoringResult": results}])

    if action == "ClearVariableMonitoring":
        ok, error, results = store.clear_monitoring(evse_id, payload)
        if not ok:
            core.log_ocpp(evse_id, "ClearVariableMonitoring", {"status": "Rejected", "reason": error})
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        cleared = sum(1 for item in results if item["status"] == "Accepted")
        core.log_ocpp(evse_id, "ClearVariableMonitoring", {"cleared": cleared, "results": results})
        return json.dumps([3, unique_id, {"clearMonitoringResult": results}])

    if action == "GetMonitoringReport":
        ok, error, data = store.report(evse_id, payload)
        if not ok:
            core.log_ocpp(evse_id, "GetMonitoringReport", {"status": "Rejected", "reason": error})
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        core.log_ocpp(
            evse_id,
            "GetMonitoringReport",
            {"requestId": data["requestId"], "count": len(data["monitoringData"]), "status": data["status"]},
        )
        return json.dumps([3, unique_id, data])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


def get_monitoring_store(core: Any) -> MonitoringStore:
    """Return the per-core variable monitoring store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = MonitoringStore()
            _STORES[core] = store
        return store
