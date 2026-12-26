"""OCPP 2.0.1 device-model event ingestion (NotifyEvent).

Stations report device-model events through the ``NotifyEvent`` WebSocket action:

* A notification requires an ISO-8601 ``generatedAt`` timestamp (no more than 30 days
  old and never in the future), a non-negative ``seqNo``, optional ``tbc`` and a bounded
  ``eventData`` batch (1..32 entries).
* Each entry validates ``eventId``, ``cause``, ``trigger`` (``Alerting`` / ``Delta`` /
  ``Periodic``), ``eventNotificationType`` (``HardWiredNotification`` /
  ``HardWiredMonitor`` / ``PreconfiguredMonitor`` / ``CustomMonitor``), a non-empty
  ``actualValue``, optional ``techCode``/``techInfo``/``cleared``/``transactionId``/
  ``variableMonitoringId`` and safe ``component``/``variable`` names. Entry timestamps
  must not be newer than ``generatedAt``, in the future or older than 30 days.
* Malformed payloads return ``FormationViolation`` CALLERRORs without mutating history.
* History is bounded to 100 flattened events per EVSE with monotonic sequence numbers;
  ``summary`` feeds the OCPP 2.0.1 device model with ``count``, ``cleared``, ``last`` and
  newest-first ``events``.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

EVENT_ACTIONS = ("NotifyEvent",)
TRIGGERS = ("Alerting", "Delta", "Periodic")
NOTIFICATION_TYPES = (
    "HardWiredNotification",
    "HardWiredMonitor",
    "PreconfiguredMonitor",
    "CustomMonitor",
)
MAX_EVENTS_PER_EVSE = 100
MAX_EVENT_DATA = 32
MAX_EVENT_AGE_S = 30 * 24 * 3600.0
MAX_ID = 2_147_483_647
MAX_NAME_LEN = 64
MAX_VALUE_LEN = 128
MAX_TECH_CODE_LEN = 32
MAX_TECH_INFO_LEN = 256
_STORES: weakref.WeakKeyDictionary[object, "EventStore"] = weakref.WeakKeyDictionary()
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


def _has_control(text: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _safe_text(raw: Any, max_len: int) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > max_len or _has_control(text):
        return None
    return text


def _non_negative_int(raw: Any) -> int | None:
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= MAX_ID:
        return None
    return raw


def _parse_component(raw: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "component must be an object"
    name = _safe_text(raw.get("name"), MAX_NAME_LEN)
    if name is None:
        return None, f"component.name must be 1-{MAX_NAME_LEN} safe characters"
    instance_raw = raw.get("instance")
    instance: str | None = None
    if instance_raw is not None:
        instance = _safe_text(instance_raw, MAX_NAME_LEN)
        if instance is None:
            return None, f"component.instance must be 1-{MAX_NAME_LEN} safe characters"
    evse_id: int | None = None
    connector_id: int | None = None
    evse_raw = raw.get("evse")
    if evse_raw is not None:
        if not isinstance(evse_raw, dict):
            return None, "component.evse must be an object"
        evse_id = _non_negative_int(evse_raw.get("id"))
        if evse_id is None:
            return None, "component.evse.id must be a non-negative integer"
        connector_raw = evse_raw.get("connectorId")
        if connector_raw is not None:
            connector_id = _non_negative_int(connector_raw)
            if connector_id is None:
                return None, "component.evse.connectorId must be a non-negative integer"
    return (
        {
            "name": name,
            "instance": instance,
            "evseId": evse_id,
            "connectorId": connector_id,
        },
        "",
    )


def _parse_variable(raw: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "variable must be an object"
    name = _safe_text(raw.get("name"), MAX_NAME_LEN)
    if name is None:
        return None, f"variable.name must be 1-{MAX_NAME_LEN} safe characters"
    instance_raw = raw.get("instance")
    instance: str | None = None
    if instance_raw is not None:
        instance = _safe_text(instance_raw, MAX_NAME_LEN)
        if instance is None:
            return None, f"variable.instance must be 1-{MAX_NAME_LEN} safe characters"
    return {"name": name, "instance": instance}, ""


def _parse_optional_timestamp(
    payload: dict[str, Any],
    key: str,
    now: float,
) -> tuple[float | None, str]:
    parsed = _parse_iso(payload.get(key))
    if parsed is None:
        return None, f"{key} must be an ISO-8601 timestamp"
    if parsed > now:
        return None, f"{key} must not be in the future"
    if now - parsed > MAX_EVENT_AGE_S:
        return None, f"{key} is older than 30 days"
    return parsed, ""


def _parse_event(
    raw: Any,
    generated_ts: float,
    now: float,
) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "eventData entries must be objects"
    event_id = _non_negative_int(raw.get("eventId"))
    if event_id is None:
        return None, "eventId must be a non-negative integer"
    ts = _parse_iso(raw.get("timestamp"))
    if ts is None:
        return None, "timestamp must be an ISO-8601 timestamp"
    if ts > now:
        return None, "timestamp must not be in the future"
    if ts > generated_ts:
        return None, "timestamp must not be after generatedAt"
    if now - ts > MAX_EVENT_AGE_S:
        return None, "timestamp is older than 30 days"
    trigger = raw.get("trigger")
    if trigger not in TRIGGERS:
        return None, "trigger is invalid"
    cause = _non_negative_int(raw.get("cause"))
    if cause is None:
        return None, "cause must be a non-negative integer"
    actual_value = _safe_text(raw.get("actualValue"), MAX_VALUE_LEN)
    if actual_value is None:
        return None, f"actualValue must be 1-{MAX_VALUE_LEN} safe characters"
    notification_type = raw.get("eventNotificationType")
    if notification_type not in NOTIFICATION_TYPES:
        return None, "eventNotificationType is invalid"
    tech_code: str | None = None
    if raw.get("techCode") is not None:
        tech_code = _safe_text(raw.get("techCode"), MAX_TECH_CODE_LEN)
        if tech_code is None:
            return None, f"techCode must be 1-{MAX_TECH_CODE_LEN} safe characters"
    tech_info: str | None = None
    if raw.get("techInfo") is not None:
        tech_info = _safe_text(raw.get("techInfo"), MAX_TECH_INFO_LEN)
        if tech_info is None:
            return None, f"techInfo must be 1-{MAX_TECH_INFO_LEN} safe characters"
    cleared_raw = raw.get("cleared", False)
    if not isinstance(cleared_raw, bool):
        return None, "cleared must be a boolean"
    transaction_id: int | None = None
    if raw.get("transactionId") is not None:
        transaction_id = _non_negative_int(raw.get("transactionId"))
        if transaction_id is None:
            return None, "transactionId must be a non-negative integer"
    monitoring_id: int | None = None
    if raw.get("variableMonitoringId") is not None:
        monitoring_id = _non_negative_int(raw.get("variableMonitoringId"))
        if monitoring_id is None:
            return None, "variableMonitoringId must be a non-negative integer"
    component, component_error = _parse_component(raw.get("component"))
    if component is None:
        return None, component_error
    variable, variable_error = _parse_variable(raw.get("variable"))
    if variable is None:
        return None, variable_error
    return (
        {
            "eventId": event_id,
            "trigger": trigger,
            "cause": cause,
            "timestamp": _iso(ts),
            "actualValue": actual_value,
            "eventNotificationType": notification_type,
            "techCode": tech_code,
            "techInfo": tech_info,
            "cleared": cleared_raw,
            "transactionId": transaction_id,
            "variableMonitoringId": monitoring_id,
            "component": component["name"],
            "componentInstance": component["instance"],
            "variable": variable["name"],
            "variableInstance": variable["instance"],
            "evseId": component["evseId"],
            "connectorId": component["connectorId"],
        },
        "",
    )


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "sequence": record["sequence"],
        "eventId": record["eventId"],
        "eventNotificationType": record["eventNotificationType"],
        "trigger": record["trigger"],
        "cause": record["cause"],
        "timestamp": record["timestamp"],
        "generatedAt": record["generatedAt"],
        "seqNo": record["seqNo"],
        "tbc": record["tbc"],
        "actualValue": record["actualValue"],
        "techCode": record["techCode"],
        "techInfo": record["techInfo"],
        "cleared": record["cleared"],
        "transactionId": record["transactionId"],
        "variableMonitoringId": record["variableMonitoringId"],
        "component": record["component"],
        "componentInstance": record["componentInstance"],
        "variable": record["variable"],
        "variableInstance": record["variableInstance"],
        "evseId": record["evseId"],
        "connectorId": record["connectorId"],
        "receivedAt": record["receivedAt"],
    }


class EventStore:
    """Bounded per-EVSE device-model event history."""

    def __init__(self) -> None:
        self._events: dict[str, list[dict[str, Any]]] = {}
        self._sequences: dict[str, int] = {}
        self._lock = threading.RLock()

    def record(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        generated_ts, generated_error = _parse_optional_timestamp(payload, "generatedAt", now)
        if generated_ts is None:
            return "Rejected", None, generated_error
        generated_at = _iso(generated_ts)
        seq_no = _non_negative_int(payload.get("seqNo"))
        if seq_no is None:
            return "Rejected", None, "seqNo must be a non-negative integer"
        tbc_raw = payload.get("tbc", False)
        if not isinstance(tbc_raw, bool):
            return "Rejected", None, "tbc must be a boolean"
        raw_events = payload.get("eventData")
        if not isinstance(raw_events, list) or not raw_events or len(raw_events) > MAX_EVENT_DATA:
            return (
                "Rejected",
                None,
                f"eventData must be a non-empty list of at most {MAX_EVENT_DATA} entries",
            )
        parsed: list[dict[str, Any]] = []
        for raw in raw_events:
            fields, reason = _parse_event(raw, generated_ts, now)
            if fields is None:
                return "Rejected", None, reason
            parsed.append(fields)
        with self._lock:
            bucket = self._events.setdefault(evse_id, [])
            next_sequence = self._sequences.get(evse_id, 0)
            accepted: list[dict[str, Any]] = []
            for fields in parsed:
                next_sequence += 1
                record = {
                    **fields,
                    "sequence": next_sequence,
                    "generatedAt": generated_at,
                    "seqNo": seq_no,
                    "tbc": tbc_raw,
                    "receivedAt": _iso(now),
                }
                bucket.append(record)
                accepted.append(_public(record))
            self._sequences[evse_id] = next_sequence
            if len(bucket) > MAX_EVENTS_PER_EVSE:
                del bucket[: len(bucket) - MAX_EVENTS_PER_EVSE]
        alerting = sum(1 for event in accepted if event["trigger"] == "Alerting" and not event["cleared"])
        notification = {
            "seqNo": seq_no,
            "generatedAt": generated_at,
            "tbc": tbc_raw,
            "count": len(accepted),
            "alerting": alerting,
            "sequenceStart": accepted[0]["sequence"],
            "sequenceEnd": accepted[-1]["sequence"],
        }
        return "Accepted", notification, ""

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            events = [_public(record) for record in self._events.get(evse_id, [])]
        cleared = sum(1 for event in events if event["cleared"])
        return {
            "count": len(events),
            "cleared": cleared,
            "last": events[-1] if events else None,
            "events": list(reversed(events)),
        }


def handle_event_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP event action and return a serialized CALLRESULT/CALLERROR."""
    if action != "NotifyEvent":
        return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])
    store = get_event_store(core)
    status, notification, reason = store.record(evse_id, payload)
    if status != "Accepted" or notification is None:
        core.log_ocpp(evse_id, "NotifyEvent", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 NotifyEvent rejected ({reason}).")
        return json.dumps([4, unique_id, "FormationViolation", reason, {}])
    core.log_ocpp(
        evse_id,
        "NotifyEvent",
        {
            "status": "Accepted",
            "seqNo": notification["seqNo"],
            "generatedAt": notification["generatedAt"],
            "count": notification["count"],
            "alerting": notification["alerting"],
        },
    )
    level = "warning" if notification["alerting"] else "info"
    core.add_alert(
        level,
        evse_id,
        f"OCPP 2.0.1 NotifyEvent recorded ({notification['count']} events, seqNo {notification['seqNo']}).",
    )
    return json.dumps([3, unique_id, {}])


def get_event_store(core: Any) -> EventStore:
    """Return the per-core event store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = EventStore()
            _STORES[core] = store
        return store
