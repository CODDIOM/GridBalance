"""OCPP 2.0.1 display message lifecycle (SetDisplayMessage / GetDisplayMessages / ClearDisplayMessage).

The adapter exposes the station display surface as incoming OCPP actions:

* ``SetDisplayMessage`` validates one ``MessageInfo`` (positive id, supported priority,
  state and format, bounded/control-char-free language and content, http(s) URI content,
  ISO start/end window and positive transaction id), replaces messages by id and returns
  ``Accepted`` / ``Replaced`` / ``Rejected`` / ``NotSupportedPriority`` /
  ``NotSupportedState`` / ``NotSupportedMessageFormat``.
* ``ClearDisplayMessage`` removes a stored message by id (``Accepted`` / ``Unknown`` /
  ``Rejected``).
* ``GetDisplayMessages`` filters by ``id`` list, ``priority`` and ``state``; an empty
  match returns ``Unknown`` and malformed filters produce ``FormationViolation``.
* Expired messages are lazily purged on every access and each EVSE is bounded to 12
  messages; ``summary`` feeds the OCPP 2.0.1 device model.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

DISPLAY_ACTIONS = ("SetDisplayMessage", "GetDisplayMessages", "ClearDisplayMessage")
DISPLAY_PRIORITIES = ("AlwaysFront", "InFront", "NormalCycle")
DISPLAY_STATES = ("Charging", "Faulted", "Idle", "Unavailable")
DISPLAY_FORMATS = ("ASCII", "HTML", "URI", "UTF8")
MAX_MESSAGES_PER_EVSE = 12
MAX_CONTENT_LEN = 512
MAX_URI_LEN = 1024
MAX_LANGUAGE_LEN = 16
MAX_FILTER_IDS = 32
MAX_ID = 2_147_483_647
_STORES: weakref.WeakKeyDictionary[object, "DisplayMessageStore"] = weakref.WeakKeyDictionary()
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


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value <= MAX_ID else None
    return None


def _safe_text(value: Any, max_len: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > max_len:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return None
    return text


def _public(record: dict[str, Any], now: float) -> dict[str, Any]:
    start_ts = record["startTs"]
    end_ts = record["endTs"]
    active = (start_ts is None or start_ts <= now) and (end_ts is None or now < end_ts)
    return {
        "id": record["id"],
        "priority": record["priority"],
        "state": record["state"],
        "message": dict(record["message"]),
        "startDateTime": record["startDateTime"],
        "endDateTime": record["endDateTime"],
        "transactionId": record["transactionId"],
        "active": active,
        "createdAt": record["createdAt"],
        "updatedAt": record["updatedAt"],
    }


def _validate_entry(raw: Any, now: float) -> tuple[str, dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return "Rejected", None, "message must be an object"
    msg_id = _positive_int(raw.get("id"))
    if msg_id is None:
        return "Rejected", None, "id must be a positive integer"
    priority = raw.get("priority")
    if priority not in DISPLAY_PRIORITIES:
        return "NotSupportedPriority", None, "unsupported display priority"
    raw_state = raw.get("state", "Charging")
    if raw_state not in DISPLAY_STATES:
        return "NotSupportedState", None, "unsupported display state"
    message = raw.get("message")
    if not isinstance(message, dict):
        return "Rejected", None, "message content object is required"
    fmt = message.get("format", "UTF8")
    if fmt not in DISPLAY_FORMATS:
        return "NotSupportedMessageFormat", None, "unsupported message format"
    language_raw = message.get("language", "en")
    if (
        not isinstance(language_raw, str)
        or not 2 <= len(language_raw.strip()) <= MAX_LANGUAGE_LEN
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in language_raw.strip())
    ):
        return "Rejected", None, "language must be 2-16 safe characters"
    limit = MAX_URI_LEN if fmt == "URI" else MAX_CONTENT_LEN
    content = _safe_text(message.get("content"), limit)
    if content is None:
        return "Rejected", None, "content is missing, too long or unsafe"
    if fmt == "URI" and not content.startswith(("http://", "https://")):
        return "Rejected", None, "URI content must use http(s)"

    start_raw = raw.get("startDateTime")
    end_raw = raw.get("endDateTime")
    start_ts: float | None = None
    end_ts: float | None = None
    if start_raw is not None:
        start_ts = _parse_iso(start_raw)
        if start_ts is None:
            return "Rejected", None, "startDateTime must be an ISO-8601 timestamp"
    if end_raw is not None:
        end_ts = _parse_iso(end_raw)
        if end_ts is None:
            return "Rejected", None, "endDateTime must be an ISO-8601 timestamp"
    if end_ts is not None and end_ts <= now:
        return "Rejected", None, "endDateTime is in the past"
    if start_ts is not None and end_ts is not None and end_ts <= start_ts:
        return "Rejected", None, "endDateTime must be after startDateTime"

    tx_raw = raw.get("transactionId")
    tx_id: int | None = None
    if tx_raw is not None:
        tx_id = _positive_int(tx_raw)
        if tx_id is None:
            return "Rejected", None, "transactionId must be a positive integer"

    fields: dict[str, Any] = {
        "id": msg_id,
        "priority": priority,
        "state": raw_state,
        "message": {"format": fmt, "language": language_raw.strip(), "content": content},
        "startDateTime": _iso(start_ts) if start_ts is not None else None,
        "endDateTime": _iso(end_ts) if end_ts is not None else None,
        "transactionId": tx_id,
        "startTs": start_ts,
        "endTs": end_ts,
    }
    return "Accepted", fields, ""


class DisplayMessageStore:
    """Bounded per-EVSE display message store with expiry purge and filtering."""

    def __init__(self) -> None:
        self._messages: dict[str, dict[int, dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def _purge(self, evse_id: str, now: float) -> None:
        bucket = self._messages.get(evse_id)
        if not bucket:
            return
        expired = [mid for mid, rec in bucket.items() if rec["endTs"] is not None and rec["endTs"] <= now]
        for mid in expired:
            del bucket[mid]
        if not bucket:
            self._messages.pop(evse_id, None)

    def set_message(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        raw = payload.get("message")
        if not isinstance(raw, dict):
            return "Rejected", None, "message must be an object"
        status, fields, reason = _validate_entry(raw, now)
        if fields is None:
            return status, None, reason
        with self._lock:
            self._purge(evse_id, now)
            bucket = self._messages.get(evse_id, {})
            replaced = fields["id"] in bucket
            if not replaced and len(bucket) >= MAX_MESSAGES_PER_EVSE:
                return "Rejected", None, f"display message capacity ({MAX_MESSAGES_PER_EVSE}) reached"
            bucket = self._messages.setdefault(evse_id, {})
            created = bucket[fields["id"]]["createdAt"] if replaced else _iso(now)
            record = {**fields, "createdAt": created, "updatedAt": _iso(now)}
            bucket[fields["id"]] = record
            public = _public(record, now)
        return ("Replaced" if replaced else "Accepted"), public, ""

    def clear_message(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        msg_id = _positive_int(payload.get("id"))
        if msg_id is None:
            return "Rejected", None, "id must be a positive integer"
        with self._lock:
            self._purge(evse_id, now)
            bucket = self._messages.get(evse_id)
            if not bucket or msg_id not in bucket:
                return "Unknown", None, "display message not found"
            record = bucket.pop(msg_id)
            if not bucket:
                self._messages.pop(evse_id, None)
        return "Accepted", _public(record, now), ""

    def list_messages(
        self,
        evse_id: str,
        payload: Any = None,
        now_ts: float | None = None,
    ) -> tuple[bool, str, dict[str, Any]]:
        now = time.time() if now_ts is None else float(now_ts)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return False, "payload must be an object", {}
        ids_filter: set[int] | None = None
        raw_ids = payload.get("id")
        if raw_ids is not None:
            if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > MAX_FILTER_IDS:
                return False, f"id filter must be a non-empty list of at most {MAX_FILTER_IDS} ids", {}
            ids_filter = set()
            for raw in raw_ids:
                parsed = _positive_int(raw)
                if parsed is None:
                    return False, "id filter contains an invalid message id", {}
                ids_filter.add(parsed)
        priority_filter = payload.get("priority")
        if priority_filter is not None and priority_filter not in DISPLAY_PRIORITIES:
            return False, "priority filter is invalid", {}
        state_filter = payload.get("state")
        if state_filter is not None and state_filter not in DISPLAY_STATES:
            return False, "state filter is invalid", {}
        request_id = payload.get("requestId")
        if request_id is not None and (
            isinstance(request_id, bool) or not isinstance(request_id, int) or request_id < 0
        ):
            return False, "requestId must be a non-negative integer", {}
        with self._lock:
            self._purge(evse_id, now)
            records = [_public(record, now) for _, record in sorted(self._messages.get(evse_id, {}).items())]
        if ids_filter is not None:
            records = [record for record in records if record["id"] in ids_filter]
        if priority_filter is not None:
            records = [record for record in records if record["priority"] == priority_filter]
        if state_filter is not None:
            records = [record for record in records if record["state"] == state_filter]
        status = "Accepted" if records else "Unknown"
        return True, "", {"requestId": request_id, "status": status, "messageInfo": records}

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self._purge(evse_id, now)
            records = [_public(record, now) for _, record in sorted(self._messages.get(evse_id, {}).items())]
        active = [record for record in records if record["active"]]
        return {"count": len(records), "active": len(active), "messages": records}


def handle_display_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP display message action and return a serialized CALLRESULT/CALLERROR."""
    store = get_display_store(core)
    if action == "SetDisplayMessage":
        status, record, reason = store.set_message(evse_id, payload)
        log_entry: dict[str, Any] = {"status": status}
        if record is not None:
            log_entry.update(
                {
                    "id": record["id"],
                    "priority": record["priority"],
                    "state": record["state"],
                    "format": record["message"]["format"],
                }
            )
        else:
            log_entry["reason"] = reason
        core.log_ocpp(evse_id, "SetDisplayMessage", log_entry)
        if status == "Accepted" and record is not None:
            core.add_alert(
                "info", evse_id, f"OCPP 2.0.1 display message {record['id']} accepted ({record['priority']})."
            )
        elif status == "Replaced" and record is not None:
            core.add_alert(
                "info", evse_id, f"OCPP 2.0.1 display message {record['id']} replaced ({record['priority']})."
            )
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 SetDisplayMessage rejected ({status}).")
        return json.dumps([3, unique_id, {"status": status}])

    if action == "ClearDisplayMessage":
        status, record, reason = store.clear_message(evse_id, payload)
        core.log_ocpp(
            evse_id,
            "ClearDisplayMessage",
            {
                "status": status,
                "id": payload.get("id") if isinstance(payload, dict) else None,
                "reason": reason,
            },
        )
        if status == "Accepted" and record is not None:
            core.add_alert("info", evse_id, f"OCPP 2.0.1 display message {record['id']} cleared.")
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 ClearDisplayMessage rejected ({status}).")
        return json.dumps([3, unique_id, {"status": status}])

    if action == "GetDisplayMessages":
        ok, error, data = store.list_messages(evse_id, payload)
        if not ok:
            core.log_ocpp(evse_id, "GetDisplayMessages", {"status": "Rejected", "reason": error})
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        core.log_ocpp(
            evse_id,
            "GetDisplayMessages",
            {
                "status": data["status"],
                "count": len(data["messageInfo"]),
                "requestId": data["requestId"],
            },
        )
        return json.dumps([3, unique_id, data])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


def get_display_store(core: Any) -> DisplayMessageStore:
    """Return the per-core display message store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = DisplayMessageStore()
            _STORES[core] = store
        return store
