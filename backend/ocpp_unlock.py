"""OCPP 2.0.1 connector unlock lifecycle (UnlockConnector).

The adapter accepts ``UnlockConnector`` over the Charge Point WebSocket:

* ``connectorId`` is required and bounded to 0..16; optional ``evseId`` must be a
  non-negative integer. Malformed payloads return ``FormationViolation`` CALLERRORs
  without mutating lock state or history.
* Connector 0/1 status is evaluated against the live EVSE: an active transaction in
  :mod:`backend.ocpp_transactions` yields ``OngoingAuthorizedTransaction`` without
  releasing the lock, otherwise the connector lock transitions to ``Unlocked``.
  Connectors 2..16 are modelled as absent and return ``UnknownConnector``.
* Each EVSE keeps explicit lock state plus a bounded 50-entry attempt history with
  monotonic sequence numbers; ``summary`` feeds the OCPP 2.0.1 device model with
  ``count``, ``unlocks``, sorted ``connectors``, ``last`` and newest-first ``history``.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

from backend.ocpp_transactions import get_transaction_registry

UNLOCK_ACTIONS = ("UnlockConnector",)
MAX_HISTORY_PER_EVSE = 50
MAX_CONNECTORS = 16
MAX_ID = 2_147_483_647
KNOWN_CONNECTORS = (0, 1)
_STORES: weakref.WeakKeyDictionary[object, "UnlockStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _non_negative_int(raw: Any, max_value: int = MAX_ID) -> int | None:
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= max_value:
        return None
    return raw


def _validate_payload(payload: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    connector_id = _non_negative_int(payload.get("connectorId"), MAX_CONNECTORS)
    if connector_id is None:
        return None, f"connectorId must be an integer between 0 and {MAX_CONNECTORS}"
    ocpp_evse_id: int | None = None
    if payload.get("evseId") is not None:
        ocpp_evse_id = _non_negative_int(payload.get("evseId"))
        if ocpp_evse_id is None:
            return None, "evseId must be a non-negative integer"
    return {"connectorId": connector_id, "evseId": ocpp_evse_id}, ""


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "sequence": record["sequence"],
        "connectorId": record["connectorId"],
        "evseId": record["evseId"],
        "status": record["status"],
        "previousLock": record["previousLock"],
        "lockState": record["lockState"],
        "changed": record["changed"],
        "timestamp": record["timestamp"],
    }


class UnlockStore:
    """Per-EVSE connector lock state and bounded unlock attempt history."""

    def __init__(self) -> None:
        self._locks: dict[str, dict[int, str]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._sequences: dict[str, int] = {}
        self._lock = threading.RLock()

    def apply(
        self,
        evse_id: str,
        payload: Any,
        *,
        busy: bool = False,
        connected: bool = False,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        fields, reason = _validate_payload(payload)
        if fields is None:
            return "Invalid", None, reason
        connector_id = fields["connectorId"]
        with self._lock:
            locks = self._locks.setdefault(evse_id, {})
            if connector_id not in KNOWN_CONNECTORS:
                status = "UnknownConnector"
                previous = "Unknown"
                lock_state = "Unknown"
                changed = False
            else:
                explicit = locks.get(connector_id)
                previous = explicit if explicit is not None else ("Locked" if connected else "Unlocked")
                if busy:
                    status = "OngoingAuthorizedTransaction"
                    lock_state = previous
                    changed = False
                else:
                    status = "Unlocked"
                    lock_state = "Unlocked"
                    changed = previous != "Unlocked"
                    locks[connector_id] = "Unlocked"
            sequence = self._sequences.get(evse_id, 0) + 1
            self._sequences[evse_id] = sequence
            record = {
                **fields,
                "sequence": sequence,
                "status": status,
                "previousLock": previous,
                "lockState": lock_state,
                "changed": changed,
                "timestamp": _iso(now),
            }
            history = self._history.setdefault(evse_id, [])
            history.append(record)
            if len(history) > MAX_HISTORY_PER_EVSE:
                del history[: len(history) - MAX_HISTORY_PER_EVSE]
            public = _public(record)
        return status, public, ""

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            locks = dict(self._locks.get(evse_id, {}))
            history = [_public(record) for record in self._history.get(evse_id, [])]
        connectors = [
            {"connectorId": connector_id, "lockState": locks[connector_id]}
            for connector_id in sorted(locks)
        ]
        unlocks = sum(1 for record in history if record["status"] == "Unlocked")
        return {
            "count": len(history),
            "unlocks": unlocks,
            "connectors": connectors,
            "last": history[-1] if history else None,
            "history": list(reversed(history)),
        }


def handle_unlock_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP unlock action and return a serialized CALLRESULT/CALLERROR."""
    if action != "UnlockConnector":
        return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])
    store = get_unlock_store(core)
    busy = get_transaction_registry(core).summary(evse_id).get("transaction") is not None
    ev = core.evses.get(evse_id)
    connected = bool(ev is not None and ev.connected_vehicle)
    status, record, reason = store.apply(evse_id, payload, busy=busy, connected=connected)
    if status == "Invalid" or record is None:
        core.log_ocpp(evse_id, "UnlockConnector", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 UnlockConnector rejected ({reason}).")
        return json.dumps([4, unique_id, "FormationViolation", reason, {}])
    core.last_commands[evse_id] = {
        "action": "UnlockConnector",
        "connectorId": record["connectorId"],
        "evseId": record["evseId"],
    }
    core.log_ocpp(
        evse_id,
        "UnlockConnector",
        {
            "status": record["status"],
            "sequence": record["sequence"],
            "connectorId": record["connectorId"],
            "evseId": record["evseId"],
            "previousLock": record["previousLock"],
            "lockState": record["lockState"],
            "changed": record["changed"],
        },
    )
    if status == "Unlocked":
        core.add_alert("info", evse_id, f"OCPP 2.0.1 UnlockConnector unlocked (connector {record['connectorId']}).")
    elif status == "OngoingAuthorizedTransaction":
        core.add_alert(
            "warning",
            evse_id,
            f"OCPP 2.0.1 UnlockConnector blocked (connector {record['connectorId']}, ongoing transaction).",
        )
    else:
        core.add_alert(
            "warning",
            evse_id,
            f"OCPP 2.0.1 UnlockConnector rejected (connector {record['connectorId']} unknown).",
        )
    return json.dumps([3, unique_id, {"status": status}])


def get_unlock_store(core: Any) -> UnlockStore:
    """Return the per-core unlock store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = UnlockStore()
            _STORES[core] = store
        return store
