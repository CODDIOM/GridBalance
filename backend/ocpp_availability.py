"""OCPP 2.0.1 connector availability lifecycle (ChangeAvailability).

The adapter accepts ``ChangeAvailability`` over the Charge Point WebSocket:

* Payloads use the OCPP 2.0.1 ``operationalStatus`` field (``Operative`` /
  ``Inoperative``) and an optional ``evse`` object (non-negative ``id`` plus optional
  ``connectorId``), while the legacy OCPP 1.6 ``type`` / ``connectorId`` fields remain
  accepted for simulator compatibility. Status names are canonicalized case-insensitively.
* Connector ids are bounded to 0..16; conflicting ``connectorId`` values between the
  top-level payload and ``evse`` are rejected. Malformed requests return
  ``FormationViolation`` CALLERRORs without mutating state or history.
* Each EVSE keeps its latest per-connector operational status plus a bounded 50-entry
  history with monotonic sequence numbers. Connector 0/1 changes also drive the live EVSE
  state (``Inoperative`` forces OFFLINE with zero current/power; ``Operative`` restores
  CHARGING/IDLE from the connected-vehicle flag).
* ``summary`` feeds the OCPP 2.0.1 device model with ``count``, ``inoperative``,
  per-connector ``connectors``, ``last`` and newest-first ``history``.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

from shared.models import EVSEStatus

AVAILABILITY_ACTIONS = ("ChangeAvailability",)
MAX_HISTORY_PER_EVSE = 50
MAX_CONNECTORS = 16
MAX_ID = 2_147_483_647
_STORES: weakref.WeakKeyDictionary[object, "AvailabilityStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _non_negative_int(raw: Any, max_value: int = MAX_ID) -> int | None:
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= max_value:
        return None
    return raw


def _parse_status(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().lower()
    if cleaned == "operative":
        return "Operative"
    if cleaned == "inoperative":
        return "Inoperative"
    return None


def _parse_connector(raw: Any) -> int | None:
    return _non_negative_int(raw, MAX_CONNECTORS)


def _validate_payload(payload: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    status_raw = payload.get("operationalStatus")
    if status_raw is None:
        status_raw = payload.get("type")
    status = _parse_status(status_raw)
    if status is None:
        return None, "operationalStatus must be Operative or Inoperative"

    top_connector: int | None = None
    if payload.get("connectorId") is not None:
        top_connector = _parse_connector(payload.get("connectorId"))
        if top_connector is None:
            return None, f"connectorId must be an integer between 0 and {MAX_CONNECTORS}"

    ocpp_evse_id: int | None = None
    evse_connector: int | None = None
    evse_raw = payload.get("evse")
    if evse_raw is not None:
        if not isinstance(evse_raw, dict):
            return None, "evse must be an object"
        ocpp_evse_id = _non_negative_int(evse_raw.get("id"))
        if ocpp_evse_id is None:
            return None, "evse.id must be a non-negative integer"
        if evse_raw.get("connectorId") is not None:
            evse_connector = _parse_connector(evse_raw.get("connectorId"))
            if evse_connector is None:
                return None, f"evse.connectorId must be an integer between 0 and {MAX_CONNECTORS}"
    if top_connector is not None and evse_connector is not None and top_connector != evse_connector:
        return None, "connectorId does not match evse.connectorId"
    connector_id = evse_connector if evse_connector is not None else top_connector
    if connector_id is None:
        connector_id = 1
    return (
        {
            "operationalStatus": status,
            "connectorId": connector_id,
            "ocppEvseId": ocpp_evse_id,
        },
        "",
    )


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "sequence": record["sequence"],
        "connectorId": record["connectorId"],
        "operationalStatus": record["operationalStatus"],
        "previousStatus": record["previousStatus"],
        "changed": record["changed"],
        "ocppEvseId": record["ocppEvseId"],
        "timestamp": record["timestamp"],
    }


class AvailabilityStore:
    """Per-EVSE connector availability state and bounded change history."""

    def __init__(self) -> None:
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._connectors: dict[str, dict[int, dict[str, Any]]] = {}
        self._sequences: dict[str, int] = {}
        self._lock = threading.RLock()

    def apply(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        fields, reason = _validate_payload(payload)
        if fields is None:
            return "Rejected", None, reason
        with self._lock:
            connectors = self._connectors.setdefault(evse_id, {})
            connector_id = fields["connectorId"]
            previous = connectors.get(connector_id, {}).get("operationalStatus", "Operative")
            sequence = self._sequences.get(evse_id, 0) + 1
            self._sequences[evse_id] = sequence
            record = {
                **fields,
                "sequence": sequence,
                "previousStatus": previous,
                "changed": previous != fields["operationalStatus"],
                "timestamp": _iso(now),
            }
            connectors[connector_id] = {
                "operationalStatus": fields["operationalStatus"],
                "changedAt": record["timestamp"],
            }
            history = self._history.setdefault(evse_id, [])
            history.append(record)
            if len(history) > MAX_HISTORY_PER_EVSE:
                del history[: len(history) - MAX_HISTORY_PER_EVSE]
            public = _public(record)
        return "Accepted", public, ""

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            current = dict(self._connectors.get(evse_id, {}))
            history = [_public(record) for record in self._history.get(evse_id, [])]
        connectors = [
            {
                "connectorId": connector_id,
                "operationalStatus": current[connector_id]["operationalStatus"],
                "changedAt": current[connector_id]["changedAt"],
            }
            for connector_id in sorted(current)
        ]
        inoperative = sum(1 for connector in connectors if connector["operationalStatus"] == "Inoperative")
        return {
            "count": len(history),
            "inoperative": inoperative,
            "connectors": connectors,
            "last": history[-1] if history else None,
            "history": list(reversed(history)),
        }


def _apply_live_evse(core: Any, evse_id: str, connector_id: int, status: str) -> None:
    ev = core.evses.get(evse_id)
    if ev is None or connector_id not in (0, 1):
        return
    if status == "Inoperative":
        ev.status = EVSEStatus.OFFLINE
        ev.current_a = 0.0
        ev.power_kw = 0.0
    else:
        ev.status = EVSEStatus.CHARGING if ev.connected_vehicle else EVSEStatus.IDLE


def handle_availability_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP availability action and return a serialized CALLRESULT/CALLERROR."""
    if action != "ChangeAvailability":
        return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])
    store = get_availability_store(core)
    status, record, reason = store.apply(evse_id, payload)
    if status != "Accepted" or record is None:
        core.log_ocpp(evse_id, "ChangeAvailability", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 ChangeAvailability rejected ({reason}).")
        return json.dumps([4, unique_id, "FormationViolation", reason, {}])
    _apply_live_evse(core, evse_id, record["connectorId"], record["operationalStatus"])
    core.last_commands[evse_id] = {
        "action": "ChangeAvailability",
        "connectorId": record["connectorId"],
        "operationalStatus": record["operationalStatus"],
    }
    core.log_ocpp(
        evse_id,
        "ChangeAvailability",
        {
            "status": "Accepted",
            "sequence": record["sequence"],
            "connectorId": record["connectorId"],
            "operationalStatus": record["operationalStatus"],
            "previousStatus": record["previousStatus"],
            "changed": record["changed"],
        },
    )
    level = "warning" if record["operationalStatus"] == "Inoperative" else "info"
    core.add_alert(
        level,
        evse_id,
        f"OCPP 2.0.1 ChangeAvailability accepted (connector {record['connectorId']} -> {record['operationalStatus']}).",
    )
    return json.dumps([3, unique_id, {"status": "Accepted"}])


def get_availability_store(core: Any) -> AvailabilityStore:
    """Return the per-core availability store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = AvailabilityStore()
            _STORES[core] = store
        return store
