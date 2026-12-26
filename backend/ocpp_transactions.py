"""OCPP 2.0.1 remote transaction control (RequestStartTransaction / RequestStopTransaction).

Remote starts reuse the same guardrails as the rest of the adapter:

* ``remoteStartId`` must be a unique positive integer (per registry) and ``idToken`` must
  pass the local authorization list (``Accepted`` only; blocked/expired/unknown tokens are
  rejected) and any active connector reservation (wrong token -> rejected, matching token
  consumes the hold);
* an occupied connector cannot be started twice; accepted starts plug the EVSE, allocate a
  monotonic ``transactionId`` and record the session in a bounded per-EVSE history;
* ``RequestStopTransaction`` only stops a known active transaction and unplugs the EVSE;
  station-originated ``TransactionEvent(Started/Ended)`` frames keep the registry in sync.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

from backend.ocpp_auth import extract_id_token, get_auth_store
from backend.ocpp_reservation import get_reservation_store

TRANSACTION_ACTIONS = ("RequestStartTransaction", "RequestStopTransaction")
MAX_TRANSACTIONS = 128
MAX_TOKEN_LEN = 64
_MAX_ID = 2_147_483_647
_REGISTRIES: weakref.WeakKeyDictionary[object, "TransactionRegistry"] = weakref.WeakKeyDictionary()
_REGISTRIES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value <= _MAX_ID else None
    if isinstance(value, float) and value.is_integer() and 0 < value <= _MAX_ID:
        return int(value)
    return None


def _valid_token(token: str) -> bool:
    return (
        bool(token)
        and len(token) <= MAX_TOKEN_LEN
        and not any(ord(ch) < 32 or ord(ch) == 127 for ch in token)
    )


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "transactionId": record["transactionId"],
        "remoteStartId": record["remoteStartId"],
        "evse_id": record["evse_id"],
        "token": record["token"],
        "tokenType": record["tokenType"],
        "authorizationStatus": record["authorizationStatus"],
        "startedAt": record["startedAt"],
        "endedAt": record["endedAt"],
        "status": record["status"],
        "reservationConsumed": record["reservationConsumed"],
    }


class TransactionRegistry:
    """Bounded per-EVSE remote transaction registry backed by the control core."""

    def __init__(self) -> None:
        self._by_evse: dict[str, list[dict[str, Any]]] = {}
        self._next_ids: dict[str, int] = {}
        self._lock = threading.RLock()

    def _records(self, evse_id: str) -> list[dict[str, Any]]:
        return self._by_evse.setdefault(evse_id, [])

    def _allocate_id(self, evse_id: str) -> int:
        next_id = self._next_ids.get(evse_id, 1)
        self._next_ids[evse_id] = next_id + 1
        return next_id

    @staticmethod
    def _prune(records: list[dict[str, Any]]) -> bool:
        if len(records) < MAX_TRANSACTIONS:
            return True
        for index, record in enumerate(records):
            if record["endedAt"] is not None:
                records.pop(index)
                return True
        return False

    def _entry(
        self,
        evse_id: str,
        transaction_id: int,
        remote_start_id: int | None,
        token: str,
        token_type: str,
        auth_status: str,
        now: float,
        reservation_consumed: bool,
    ) -> dict[str, Any]:
        return {
            "transactionId": transaction_id,
            "remoteStartId": remote_start_id,
            "evse_id": evse_id,
            "token": token,
            "tokenType": token_type,
            "authorizationStatus": auth_status,
            "startedAt": _iso(now),
            "endedAt": None,
            "status": "Active",
            "reservationConsumed": reservation_consumed,
        }

    def _duplicate_remote_start(self, remote_start_id: int) -> bool:
        return any(
            record["remoteStartId"] == remote_start_id
            for records in self._by_evse.values()
            for record in records
        )

    def start(
        self,
        evse_id: str,
        payload: Any,
        core: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        remote_start_id = _positive_int(payload.get("remoteStartId"))
        if remote_start_id is None:
            return "Rejected", None, "remoteStartId must be a positive integer"
        token, token_type = extract_id_token(payload)
        if not _valid_token(token):
            return "Rejected", None, "idToken is missing, empty, too long or has control characters"
        evse = core.evses.get(evse_id)
        if evse is None:
            return "Rejected", None, "unknown evse"
        with self._lock:
            if self._duplicate_remote_start(remote_start_id):
                return "Rejected", None, "duplicate remoteStartId"
            if evse.connected_vehicle:
                return "Rejected", None, "connector already occupied"
            auth_store = get_auth_store(core)
            auth_status, _entry = auth_store.authorize(token, token_type, now_ts=now)
            auth_store.record_authorization(evse_id, token, auth_status, now_ts=now)
            if auth_status != "Accepted":
                return "Rejected", None, f"authorization status {auth_status}"
            reservations = get_reservation_store(core)
            reserved_ok, hold = reservations.match(evse_id, token, connector_id=1, now_ts=now)
            if not reserved_ok:
                return "Rejected", None, "connector reserved for another token"
            records = self._records(evse_id)
            if not self._prune(records):
                return "Rejected", None, f"transaction history limit ({MAX_TRANSACTIONS}) reached"
            transaction_id = self._allocate_id(evse_id)
            consumed = False
            if hold is not None:
                reservations.consume(evse_id, token, connector_id=1, now_ts=now)
                core.add_alert("info", evse_id, f"OCPP 2.0.1 reservation consumed (token={token}).")
                consumed = True
            record = self._entry(
                evse_id, transaction_id, remote_start_id, token, token_type, auth_status, now, consumed
            )
            records.append(record)
            core._send_sim_action({"type": "plug", "evse_id": evse_id})
            return "Accepted", dict(record), ""

    def stop(
        self,
        evse_id: str,
        payload: Any,
        core: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        transaction_id = _positive_int(payload.get("transactionId"))
        if transaction_id is None:
            return "Rejected", None, "transactionId must be a positive integer"
        evse = core.evses.get(evse_id)
        if evse is None:
            return "Rejected", None, "unknown evse"
        with self._lock:
            records = self._records(evse_id)
            match = next((record for record in records if record["transactionId"] == transaction_id), None)
            if match is None:
                return "Rejected", None, "unknown transaction"
            if match["endedAt"] is not None:
                return "Rejected", None, "transaction already ended"
            if not evse.connected_vehicle:
                return "Rejected", None, "connector is not charging"
            match["endedAt"] = _iso(now)
            match["status"] = "Ended"
            core._send_sim_action({"type": "unplug", "evse_id": evse_id})
            return "Accepted", dict(match), ""

    def note_start(
        self,
        evse_id: str,
        token: str,
        token_type: str = "ISO14443",
        now_ts: float | None = None,
    ) -> dict[str, Any] | None:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            records = self._records(evse_id)
            active_same = next(
                (record for record in records if record["endedAt"] is None and record["token"] == token),
                None,
            )
            if active_same is not None:
                return dict(active_same)
            for record in records:
                if record["endedAt"] is None:
                    record["endedAt"] = _iso(now)
                    record["status"] = "Ended"
            if not self._prune(records):
                return None
            transaction_id = self._allocate_id(evse_id)
            entry = self._entry(evse_id, transaction_id, None, token, token_type, "Accepted", now, False)
            records.append(entry)
            return dict(entry)

    def note_end(self, evse_id: str, now_ts: float | None = None) -> list[dict[str, Any]]:
        now = time.time() if now_ts is None else float(now_ts)
        ended: list[dict[str, Any]] = []
        with self._lock:
            for record in self._records(evse_id):
                if record["endedAt"] is None:
                    record["endedAt"] = _iso(now)
                    record["status"] = "Ended"
                    ended.append(dict(record))
        return ended

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        del now_ts
        with self._lock:
            records = [_public(record) for record in self._records(evse_id)]
        active = [record for record in records if record["endedAt"] is None]
        return {
            "active": len(active),
            "transaction": active[-1] if active else None,
            "history": records[-5:],
        }


def note_transaction_start(
    core: Any,
    evse_id: str,
    token: str,
    token_type: str = "ISO14443",
    now_ts: float | None = None,
) -> dict[str, Any] | None:
    """Record a station-originated TransactionEvent(Started) in the registry."""
    return get_transaction_registry(core).note_start(evse_id, token, token_type, now_ts=now_ts)


def note_transaction_end(core: Any, evse_id: str, now_ts: float | None = None) -> list[dict[str, Any]]:
    """Close active registry transactions when a TransactionEvent(Ended) arrives."""
    return get_transaction_registry(core).note_end(evse_id, now_ts=now_ts)


def handle_transaction_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process a remote transaction action and return a serialized CALLRESULT."""
    registry = get_transaction_registry(core)
    if action == "RequestStartTransaction":
        status, record, reason = registry.start(evse_id, payload, core)
        core.log_ocpp(
            evse_id,
            "RequestStartTransaction",
            {
                "status": status,
                "reason": reason,
                "remoteStartId": payload.get("remoteStartId") if isinstance(payload, dict) else None,
                "transactionId": record["transactionId"] if record else None,
                "token": record["token"] if record else None,
            },
        )
        if status == "Accepted" and record is not None:
            core.add_alert(
                "info",
                evse_id,
                f"OCPP 2.0.1 RequestStartTransaction accepted (transaction {record['transactionId']}, token {record['token']}).",
            )
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 RequestStartTransaction rejected ({reason}).")
        response: dict[str, object] = {"status": status}
        if record is not None:
            response["transactionId"] = record["transactionId"]
        return json.dumps([3, unique_id, response])

    if action == "RequestStopTransaction":
        status, record, reason = registry.stop(evse_id, payload, core)
        core.log_ocpp(
            evse_id,
            "RequestStopTransaction",
            {
                "status": status,
                "reason": reason,
                "transactionId": payload.get("transactionId") if isinstance(payload, dict) else None,
            },
        )
        if status == "Accepted" and record is not None:
            core.add_alert(
                "info",
                evse_id,
                f"OCPP 2.0.1 RequestStopTransaction accepted (transaction {record['transactionId']}).",
            )
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 RequestStopTransaction rejected ({reason}).")
        return json.dumps([3, unique_id, {"status": status}])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


def get_transaction_registry(core: Any) -> TransactionRegistry:
    """Return the per-core transaction registry."""
    with _REGISTRIES_LOCK:
        registry = _REGISTRIES.get(core)
        if registry is None:
            registry = TransactionRegistry()
            _REGISTRIES[core] = registry
        return registry
