"""OCPP 2.0.1 Local Authorization List and offline authorization cache.

Access control is enforced by the Charge Point Management System adapter on every
``Authorize`` / ``TransactionEvent(Started)`` call:

* ``SendLocalList`` accepts ``Full`` or ``Differential`` updates (OCPP 2.0.1 ``idToken``
  objects and OCPP 1.6 ``idTag`` entries), requires a monotonically increasing ``version``
  and validates status values, token lengths, expiry timestamps and the 2000-entry bound.
* Token states follow OCPP semantics: ``Accepted``, ``Blocked``, ``Expired``, ``Invalid`` and
  ``ConcurrentTx``. Entries whose ``cacheExpiryDateTime`` / ``expiryDate`` has passed resolve
  to ``Expired`` even if their stored status was ``Accepted``.
* An empty list keeps the demo/simulator backward compatible (tokens are accepted), unless
  ``GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH=1`` enforces an explicit allow-list.
"""

from __future__ import annotations

import os
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

MAX_LOCAL_AUTH_ENTRIES = 2000
MAX_TOKEN_LEN = 64
TOKEN_STATUSES = ("Accepted", "Blocked", "Expired", "Invalid", "ConcurrentTx")
_STORES: weakref.WeakKeyDictionary[object, "LocalAuthStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def require_local_auth() -> bool:
    """True when unknown tokens are rejected even if the local list is empty."""
    return os.getenv("GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH", "").strip().lower() in ("1", "true", "yes", "on")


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


def extract_id_token(payload: Any) -> tuple[str, str]:
    """Extract ``(token, type)`` from an OCPP 2.0.1 idToken or OCPP 1.6 idTag payload."""
    if isinstance(payload, str):
        return payload.strip(), "ISO14443"
    if not isinstance(payload, dict):
        return "", "ISO14443"
    raw_token = payload.get("idToken")
    if isinstance(raw_token, dict):
        token = raw_token.get("idToken")
        if token is None:
            token = raw_token.get("idTag")
        token_type = raw_token.get("type", payload.get("type", "ISO14443"))
        return (str(token).strip() if token is not None else ""), str(token_type or "ISO14443")
    if isinstance(raw_token, str):
        return raw_token.strip(), str(payload.get("type", "ISO14443") or "ISO14443")
    raw_tag = payload.get("idTag")
    if raw_tag is not None:
        return str(raw_tag).strip(), str(payload.get("type", "ISO14443") or "ISO14443")
    return "", "ISO14443"


def _valid_token(token: str) -> bool:
    return bool(token) and len(token) <= MAX_TOKEN_LEN and not any(ord(ch) < 32 or ord(ch) == 127 for ch in token)


def _normalize_entry(raw: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "entry must be an object"
    token, token_type = extract_id_token(raw)
    if not _valid_token(token):
        return None, "idToken is missing, empty, too long or has control characters"
    info = raw.get("idTokenInfo") if isinstance(raw.get("idTokenInfo"), dict) else raw.get("idTagInfo")
    info = info if isinstance(info, dict) else {}
    status = str(info.get("status", raw.get("status", "Accepted")))
    if status not in TOKEN_STATUSES:
        return None, f"unknown token status '{status}'"
    expiry_raw = info.get("cacheExpiryDateTime", info.get("expiryDate", raw.get("expiryDate")))
    expiry_ts: float | None = None
    if expiry_raw is not None:
        expiry_ts = _parse_iso(expiry_raw)
        if expiry_ts is None:
            return None, "cacheExpiryDateTime/expiryDate must be an ISO-8601 timestamp"
    return (
        {
            "token": token,
            "type": token_type,
            "status": status,
            "expiresAt": expiry_raw if isinstance(expiry_raw, str) else None,
            "expiresTs": expiry_ts,
        },
        "",
    )


class LocalAuthStore:
    """In-memory OCPP local authorization list with monotonic versioning and expiry checks."""

    def __init__(self) -> None:
        self.version = 0
        self.entries: dict[str, dict[str, Any]] = {}
        self.last_authorization: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def send_local_list(self, payload: Any) -> tuple[str, dict[str, Any]]:
        if not isinstance(payload, dict):
            return "Failed", {"reason": "payload must be an object"}
        version_raw = payload.get("version", payload.get("listVersion"))
        if isinstance(version_raw, bool) or not isinstance(version_raw, int) or not 1 <= version_raw <= 2_147_483_647:
            return "Failed", {"reason": "version must be a positive integer"}
        update_type = str(payload.get("updateType", "Full"))
        if update_type not in ("Full", "Differential"):
            return "NotSupported", {"reason": f"unsupported updateType '{update_type}'"}
        raw_list = payload.get("localAuthorizationList", payload.get("list", []))
        if raw_list is None:
            raw_list = []
        if not isinstance(raw_list, list):
            return "Failed", {"reason": "localAuthorizationList must be a list"}
        if len(raw_list) > MAX_LOCAL_AUTH_ENTRIES:
            return "Failed", {"reason": f"too many entries (limit {MAX_LOCAL_AUTH_ENTRIES})"}
        normalized: list[dict[str, Any]] = []
        seen_tokens: set[str] = set()
        for raw in raw_list:
            entry, err = _normalize_entry(raw)
            if entry is None:
                return "Failed", {"reason": err}
            if entry["token"] in seen_tokens:
                return "Failed", {"reason": f"duplicate idToken '{entry['token']}'"}
            seen_tokens.add(entry["token"])
            normalized.append(entry)
        with self._lock:
            if version_raw <= self.version:
                return "VersionMismatch", {"currentVersion": self.version}
            next_entries = {} if update_type == "Full" else dict(self.entries)
            for entry in normalized:
                next_entries[entry["token"]] = entry
            if len(next_entries) > MAX_LOCAL_AUTH_ENTRIES:
                return "Failed", {"reason": f"local list exceeds {MAX_LOCAL_AUTH_ENTRIES} entries"}
            self.entries = next_entries
            self.version = version_raw
            return "Accepted", {"version": version_raw, "updateType": update_type, "entries": len(next_entries)}

    def authorize(
        self, token: str, token_type: str = "ISO14443", now_ts: float | None = None, strict: bool | None = None
    ) -> tuple[str, dict[str, Any] | None]:
        del token_type
        now = time.time() if now_ts is None else now_ts
        with self._lock:
            if not self.entries:
                enforced = require_local_auth() if strict is None else strict
                return ("Invalid" if enforced else "Accepted"), None
            entry = self.entries.get(token)
            if entry is None:
                return "Invalid", None
            expires = entry.get("expiresTs")
            if expires is not None and float(expires) <= now:
                return "Expired", entry
            return str(entry.get("status", "Accepted")), entry

    def record_authorization(self, evse_id: str, token: str, status: str, now_ts: float | None = None) -> None:
        now = time.time() if now_ts is None else now_ts
        with self._lock:
            self.last_authorization[evse_id] = {
                "token": token or "(empty)",
                "status": status,
                "timestamp": datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            return {
                "version": self.version,
                "entries": len(self.entries),
                "blocked": sum(1 for e in self.entries.values() if e.get("status") == "Blocked"),
                "last_authorization": self.last_authorization.get(evse_id),
            }


def get_auth_store(core: Any) -> LocalAuthStore:
    """Return the per-core local authorization store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = LocalAuthStore()
            _STORES[core] = store
        return store
