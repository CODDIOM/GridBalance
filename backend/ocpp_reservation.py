"""OCPP 2.0.1 connector reservations (ReserveNow / CancelReservation / ReservationStatusUpdate).

A reservation binds a connector to a specific idToken until ``expiryDateTime``:

* Validation rejects malformed ``reservationId`` / ``connectorId``, missing or unsafe
  tokens, unparseable or past expiry timestamps, and horizons longer than 7 days.
* ``Accepted``, ``Occupied`` and ``Rejected`` follow OCPP 2.0.1 ``ReserveNowStatusEnum``.
  Re-using the same ``reservationId`` replaces the existing hold; a different id on an
  already-reserved connector returns ``Occupied``.
* ``active()`` / ``match()`` / ``consume()`` lazily expire stale holds, so the WS adapter
  can enforce that only the reserving token starts a transaction on that connector.
"""

from __future__ import annotations

import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

from backend.ocpp_auth import extract_id_token

MAX_RESERVATIONS = 500
MAX_RESERVATION_HORIZON_S = 7 * 86400.0
MAX_CONNECTOR_ID = 32
MAX_TOKEN_LEN = 64
RESERVATION_UPDATE_STATUSES = ("Expired", "Removed")
_STORES: weakref.WeakKeyDictionary[object, "ReservationStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _parse_iso(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value <= 2_147_483_647 else None
    if isinstance(value, float) and value.is_integer() and 0 < value <= 2_147_483_647:
        return int(value)
    return None


def _connector(value: Any) -> int | None:
    if value is None:
        return 1
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= MAX_CONNECTOR_ID else None
    if isinstance(value, float) and value.is_integer() and 0 <= value <= MAX_CONNECTOR_ID:
        return int(value)
    return None


def _valid_token(token: str) -> bool:
    return (
        bool(token)
        and len(token) <= MAX_TOKEN_LEN
        and not any(ord(ch) < 32 or ord(ch) == 127 for ch in token)
    )


def _connector_matches(record_connector: int, wanted: int | None) -> bool:
    if wanted is None:
        return True
    return record_connector == wanted or record_connector == 0 or wanted == 0


def _connectors_conflict(a: int, b: int) -> bool:
    return a == b or a == 0 or b == 0


class ReservationStore:
    """Bounded in-memory OCPP 2.0.1 reservation table with lazy expiry."""

    def __init__(self) -> None:
        self._by_evse: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def _purge(self, evse_id: str, now_ts: float) -> int:
        items = self._by_evse.get(evse_id, [])
        kept = [rec for rec in items if float(rec["expiresTs"]) > now_ts]
        removed = len(items) - len(kept)
        if kept:
            self._by_evse[evse_id] = kept
        else:
            self._by_evse.pop(evse_id, None)
        return removed

    def _total(self) -> int:
        return sum(len(items) for items in self._by_evse.values())

    def reserve(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
        occupied: bool = False,
    ) -> tuple[str, dict[str, Any] | None, str]:
        """Validate and store a reservation; returns (status, record, reason)."""
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        reservation_id = _positive_int(payload.get("reservationId"))
        if reservation_id is None:
            return "Rejected", None, "reservationId must be a positive integer"
        connector_id = _connector(payload.get("connectorId"))
        if connector_id is None:
            return "Rejected", None, "connectorId must be an integer between 0 and 32"
        token, token_type = extract_id_token(payload)
        if not _valid_token(token):
            return "Rejected", None, "idToken is missing, empty, too long or has control characters"
        raw_expiry = payload.get("expiryDateTime", payload.get("expiryDate"))
        expires_ts = _parse_iso(raw_expiry)
        now = time.time() if now_ts is None else float(now_ts)
        if expires_ts is None:
            return "Rejected", None, "expiryDateTime must be an ISO-8601 timestamp"
        if expires_ts <= now:
            return "Rejected", None, "expiryDateTime is in the past"
        if expires_ts - now > MAX_RESERVATION_HORIZON_S:
            return "Rejected", None, "expiryDateTime is more than 7 days ahead"
        with self._lock:
            self._purge(evse_id, now)
            existing = self._by_evse.get(evse_id, [])
            if occupied:
                return "Occupied", None, "connector is occupied by a vehicle"
            conflict = next(
                (
                    rec
                    for rec in existing
                    if _connectors_conflict(int(rec["connectorId"]), connector_id)
                    and rec["reservationId"] != reservation_id
                ),
                None,
            )
            if conflict is not None:
                return "Occupied", None, f"connector {connector_id} is already reserved"
            replacing = any(rec["reservationId"] == reservation_id for rec in existing)
            if not replacing and self._total() >= MAX_RESERVATIONS:
                return "Rejected", None, f"reservation limit {MAX_RESERVATIONS} reached"
            record: dict[str, Any] = {
                "reservationId": reservation_id,
                "evse_id": evse_id,
                "connectorId": connector_id,
                "token": token,
                "tokenType": token_type,
                "expiryDateTime": str(raw_expiry).strip(),
                "expiresTs": expires_ts,
                "connectorType": payload["connectorType"] if isinstance(payload.get("connectorType"), str) else None,
                "status": "Accepted",
            }
            kept = [rec for rec in existing if rec["reservationId"] != reservation_id]
            kept.append(record)
            self._by_evse[evse_id] = kept
            return "Accepted", dict(record), ""

    def cancel(self, evse_id: str, reservation_id: Any, now_ts: float | None = None) -> dict[str, Any] | None:
        rid = _positive_int(reservation_id)
        if rid is None:
            return None
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self._purge(evse_id, now)
            items = self._by_evse.get(evse_id, [])
            for idx, rec in enumerate(items):
                if rec["reservationId"] == rid:
                    removed = items.pop(idx)
                    if not items:
                        self._by_evse.pop(evse_id, None)
                    return removed
        return None

    def active(
        self,
        evse_id: str,
        connector_id: int | None = None,
        now_ts: float | None = None,
    ) -> dict[str, Any] | None:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self._purge(evse_id, now)
            for rec in self._by_evse.get(evse_id, []):
                if _connector_matches(int(rec["connectorId"]), connector_id):
                    return dict(rec)
        return None

    def list_active(self, evse_id: str, now_ts: float | None = None) -> list[dict[str, Any]]:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self._purge(evse_id, now)
            return [dict(rec) for rec in self._by_evse.get(evse_id, [])]

    def match(
        self,
        evse_id: str,
        token: str,
        connector_id: int = 1,
        now_ts: float | None = None,
    ) -> tuple[bool, dict[str, Any] | None]:
        """Return (allowed, reservation): no hold or matching token allows the session."""
        rec = self.active(evse_id, connector_id=connector_id, now_ts=now_ts)
        if rec is None:
            return True, None
        return bool(token) and rec["token"] == token, rec

    def consume(
        self,
        evse_id: str,
        token: str,
        connector_id: int = 1,
        now_ts: float | None = None,
    ) -> dict[str, Any] | None:
        """Remove and return the reservation matching ``token`` when its session starts."""
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self._purge(evse_id, now)
            items = self._by_evse.get(evse_id, [])
            for idx, rec in enumerate(items):
                if _connector_matches(int(rec["connectorId"]), connector_id) and rec["token"] == token:
                    removed = items.pop(idx)
                    if not items:
                        self._by_evse.pop(evse_id, None)
                    return removed
        return None

    def handle_status_update(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None]:
        """Process a charger-originated ReservationStatusUpdate (Expired / Removed)."""
        if not isinstance(payload, dict):
            return "Rejected", None
        rid = _positive_int(payload.get("reservationId"))
        update_status = str(payload.get("reservationUpdateStatus", ""))
        if rid is None or update_status not in RESERVATION_UPDATE_STATUSES:
            return "Rejected", None
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self._purge(evse_id, now)
            items = self._by_evse.get(evse_id, [])
            for idx, rec in enumerate(items):
                if rec["reservationId"] == rid:
                    removed = items.pop(idx)
                    if not items:
                        self._by_evse.pop(evse_id, None)
                    return "Accepted", removed
        return "Unknown", None

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        items = self.list_active(evse_id, now_ts=now_ts)
        return {"active": len(items), "reservation": items[0] if items else None}


def get_reservation_store(core: Any) -> ReservationStore:
    """Return the per-core reservation store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = ReservationStore()
            _STORES[core] = store
        return store
