"""OCPP 2.0.1 SecurityEventNotification validation, classification and bounded history.

The adapter records station-originated security notifications per EVSE:

* ``SecurityEventNotification`` requires a bounded, control-character-free event ``type``
  and optionally accepts an ISO-8601 ``timestamp`` (not in the future, at most 30 days
  old) and bounded ``techInfo`` text. Missing timestamps default to the receive time for
  backward compatibility with existing station simulators.
* Events are classified as ``critical`` for tamper/invalid/failure/attack/breach keywords
  and ``warning`` otherwise; malformed payloads return ``FormationViolation`` CALLERRORs
  and never mutate the stored history.
* History is capped at 50 events per EVSE (oldest pruned first) and ``summary`` feeds the
  OCPP 2.0.1 device model with ``count``, ``critical``, ``last`` and newest-first events.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

SECURITY_EVENT_ACTIONS = ("SecurityEventNotification",)
MAX_EVENTS_PER_EVSE = 50
MAX_TYPE_LEN = 64
MAX_TECH_INFO_LEN = 512
MAX_EVENT_AGE_S = 30 * 24 * 3600.0
DEFAULT_TECH_INFO = "OCPP 2.0.1 security notice"
CRITICAL_KEYWORDS = (
    "tamper",
    "invalid",
    "fail",
    "attack",
    "breach",
    "unauthorized",
    "malicious",
)
_STORES: weakref.WeakKeyDictionary[object, "SecurityEventStore"] = weakref.WeakKeyDictionary()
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


def _classify(event_type: str) -> str:
    lowered = event_type.lower()
    return "critical" if any(keyword in lowered for keyword in CRITICAL_KEYWORDS) else "warning"


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "sequence": record["sequence"],
        "type": record["type"],
        "severity": record["severity"],
        "techInfo": record["techInfo"],
        "timestamp": record["timestamp"],
        "receivedAt": record["receivedAt"],
    }


def _validate_payload(payload: Any, now: float) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    event_type = _safe_text(payload.get("type"), MAX_TYPE_LEN)
    if event_type is None:
        return None, f"type must be 1-{MAX_TYPE_LEN} safe characters"
    timestamp_raw = payload.get("timestamp")
    if timestamp_raw is None:
        timestamp_ts = now
    else:
        parsed = _parse_iso(timestamp_raw)
        if parsed is None:
            return None, "timestamp must be an ISO-8601 timestamp"
        if parsed > now:
            return None, "timestamp must not be in the future"
        if now - parsed > MAX_EVENT_AGE_S:
            return None, "timestamp is older than 30 days"
        timestamp_ts = parsed
    tech_raw = payload.get("techInfo")
    if tech_raw is None:
        tech_info = DEFAULT_TECH_INFO
    else:
        if not isinstance(tech_raw, str):
            return None, "techInfo must be a string"
        cleaned = tech_raw.strip()
        if len(cleaned) > MAX_TECH_INFO_LEN or _has_control(cleaned):
            return None, f"techInfo must be at most {MAX_TECH_INFO_LEN} safe characters"
        tech_info = cleaned or DEFAULT_TECH_INFO
    return (
        {
            "type": event_type,
            "severity": _classify(event_type),
            "techInfo": tech_info,
            "timestamp": _iso(timestamp_ts),
        },
        "",
    )


class SecurityEventStore:
    """Bounded per-EVSE security event history with classification."""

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
        fields, reason = _validate_payload(payload, now)
        if fields is None:
            return "Rejected", None, reason
        with self._lock:
            bucket = self._events.setdefault(evse_id, [])
            sequence = self._sequences.get(evse_id, 0) + 1
            self._sequences[evse_id] = sequence
            record = {
                **fields,
                "sequence": sequence,
                "receivedAt": _iso(now),
            }
            bucket.append(record)
            if len(bucket) > MAX_EVENTS_PER_EVSE:
                del bucket[: len(bucket) - MAX_EVENTS_PER_EVSE]
            public = _public(record)
        return "Accepted", public, ""

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            events = [_public(record) for record in self._events.get(evse_id, [])]
        critical = sum(1 for event in events if event["severity"] == "critical")
        return {
            "count": len(events),
            "critical": critical,
            "last": events[-1] if events else None,
            "events": list(reversed(events)),
        }


def handle_security_event_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP security event action and return a serialized CALLRESULT/CALLERROR."""
    if action != "SecurityEventNotification":
        return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])
    store = get_security_event_store(core)
    status, record, reason = store.record(evse_id, payload)
    if status != "Accepted" or record is None:
        core.log_ocpp(evse_id, "SecurityEventNotification", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 SecurityEventNotification rejected ({reason}).")
        return json.dumps([4, unique_id, "FormationViolation", reason, {}])
    core.log_ocpp(
        evse_id,
        "SecurityEventNotification",
        {
            "status": "Accepted",
            "sequence": record["sequence"],
            "type": record["type"],
            "severity": record["severity"],
            "techInfo": record["techInfo"],
            "timestamp": record["timestamp"],
        },
    )
    level = "critical" if record["severity"] == "critical" else "warning"
    core.add_alert(
        level,
        evse_id,
        f"OCPP 2.0.1 security event {record['type']} recorded ({record['severity']}).",
    )
    return json.dumps([3, unique_id, {}])


def get_security_event_store(core: Any) -> SecurityEventStore:
    """Return the per-core security event store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = SecurityEventStore()
            _STORES[core] = store
        return store
