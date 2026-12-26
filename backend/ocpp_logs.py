"""OCPP 2.0.1 log collection lifecycle (GetLog / LogStatusNotification).

The adapter manages on-demand diagnostics/security log uploads for each EVSE:

* ``GetLog`` validates ``logType`` (``DiagnosticsLog`` / ``SecurityLog``), a positive
  unique ``requestId``, an http(s) ``remoteLocation`` without credentials/control
  characters, bounded retry/interval values and an ISO oldest/latest window (never in
  the future, oldest <= latest).
* A new valid request cancels any active job (marking it ``AcceptedCanceled``) and returns
  ``AcceptedCanceled``; otherwise it returns ``Accepted`` with a deterministic filename.
  History is bounded to 20 jobs per EVSE, pruning the oldest completed job first.
* ``LogStatusNotification`` enforces valid transitions
  (``Accepted -> Uploading/Uploaded/UploadFailure/AcceptedCanceled`` and
  ``Uploading -> Uploaded/UploadFailure/AcceptedCanceled``), rejects unknown/completed
  requests and accepts ``Idle`` only when no upload is active.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

LOG_ACTIONS = ("GetLog", "LogStatusNotification")
LOG_TYPES = ("DiagnosticsLog", "SecurityLog")
LOG_STATUSES = ("Idle", "Uploaded", "UploadFailure", "Uploading", "AcceptedCanceled")
ACTIVE_JOB_STATUSES = ("Accepted", "Uploading")
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "Accepted": ("Uploading", "Uploaded", "UploadFailure", "AcceptedCanceled"),
    "Uploading": ("Uploaded", "UploadFailure", "AcceptedCanceled"),
}
MAX_LOG_JOBS = 20
MAX_RETRIES = 10
MAX_RETRY_INTERVAL_S = 300
MAX_URL_LEN = 512
MAX_ID = 2_147_483_647
_STORES: weakref.WeakKeyDictionary[object, "LogStore"] = weakref.WeakKeyDictionary()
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


def _validate_url(raw: Any) -> tuple[str | None, str]:
    if not isinstance(raw, str):
        return None, "remoteLocation must be an http(s) URL"
    url = raw.strip()
    if not url or len(url) > MAX_URL_LEN or any(ord(ch) <= 32 or ord(ch) == 127 for ch in url):
        return None, "remoteLocation must be an http(s) URL"
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None, "remoteLocation must be an http(s) URL"
    return url, ""


def _bounded_int(value: Any, minimum: int, maximum: int, name: str) -> tuple[int | None, str]:
    if value is None:
        return None, ""
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        return None, f"{name} must be an integer between {minimum} and {maximum}"
    return value, ""


def _public(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "requestId": job["requestId"],
        "logType": job["logType"],
        "remoteLocation": job["remoteLocation"],
        "oldestTimestamp": job["oldestTimestamp"],
        "latestTimestamp": job["latestTimestamp"],
        "retries": job["retries"],
        "retryInterval": job["retryInterval"],
        "filename": job["filename"],
        "status": job["status"],
        "active": job["status"] in ACTIVE_JOB_STATUSES,
        "canceledRequestId": job["canceledRequestId"],
        "createdAt": job["createdAt"],
        "updatedAt": job["updatedAt"],
        "completedAt": job["completedAt"],
    }


class LogStore:
    """Bounded per-EVSE log upload job store with status transition validation."""

    def __init__(self) -> None:
        self._jobs: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def _jobs_for(self, evse_id: str) -> list[dict[str, Any]]:
        return self._jobs.setdefault(evse_id, [])

    def request_log(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", None, "payload must be an object"
        log_type = payload.get("logType")
        if log_type not in LOG_TYPES:
            return "Rejected", None, "unsupported logType"
        request_id = _positive_int(payload.get("requestId"))
        if request_id is None:
            return "Rejected", None, "requestId must be a positive integer"
        remote, url_error = _validate_url(payload.get("remoteLocation"))
        if remote is None:
            return "Rejected", None, url_error
        retries, retries_error = _bounded_int(payload.get("retries"), 0, MAX_RETRIES, "retries")
        if retries_error:
            return "Rejected", None, retries_error
        retry_interval, interval_error = _bounded_int(
            payload.get("retryInterval"), 1, MAX_RETRY_INTERVAL_S, "retryInterval"
        )
        if interval_error:
            return "Rejected", None, interval_error

        oldest_ts: float | None = None
        latest_ts: float | None = None
        oldest_iso: str | None = None
        latest_iso: str | None = None
        if payload.get("oldestTimestamp") is not None:
            oldest_ts = _parse_iso(payload.get("oldestTimestamp"))
            if oldest_ts is None:
                return "Rejected", None, "oldestTimestamp must be an ISO-8601 timestamp"
            if oldest_ts > now:
                return "Rejected", None, "oldestTimestamp must not be in the future"
            oldest_iso = _iso(oldest_ts)
        if payload.get("latestTimestamp") is not None:
            latest_ts = _parse_iso(payload.get("latestTimestamp"))
            if latest_ts is None:
                return "Rejected", None, "latestTimestamp must be an ISO-8601 timestamp"
            if latest_ts > now:
                return "Rejected", None, "latestTimestamp must not be in the future"
            latest_iso = _iso(latest_ts)
        if oldest_ts is not None and latest_ts is not None and oldest_ts > latest_ts:
            return "Rejected", None, "oldestTimestamp must not be after latestTimestamp"

        with self._lock:
            jobs = self._jobs_for(evse_id)
            if any(job["requestId"] == request_id for job in jobs):
                return "Rejected", None, f"duplicate requestId {request_id}"
            active = next((job for job in jobs if job["status"] in ACTIVE_JOB_STATUSES), None)
            canceled_id: int | None = None
            if active is not None:
                active["status"] = "AcceptedCanceled"
                active["updatedAt"] = _iso(now)
                active["completedAt"] = _iso(now)
                canceled_id = active["requestId"]
            if len(jobs) >= MAX_LOG_JOBS:
                removable = next(
                    (index for index, job in enumerate(jobs) if job["status"] not in ACTIVE_JOB_STATUSES),
                    None,
                )
                if removable is None:
                    return "Rejected", None, f"log job capacity ({MAX_LOG_JOBS}) reached"
                jobs.pop(removable)
            record: dict[str, Any] = {
                "requestId": request_id,
                "logType": log_type,
                "remoteLocation": remote,
                "oldestTimestamp": oldest_iso,
                "latestTimestamp": latest_iso,
                "retries": retries,
                "retryInterval": retry_interval,
                "filename": f"{str(log_type).lower()}-{request_id}.log",
                "status": "Accepted",
                "canceledRequestId": canceled_id,
                "createdAt": _iso(now),
                "updatedAt": _iso(now),
                "completedAt": None,
            }
            jobs.append(record)
            public = _public(record)
        status = "AcceptedCanceled" if canceled_id is not None else "Accepted"
        return status, public, ""

    def apply_status(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return False, "payload must be an object", None
        status = payload.get("status")
        if status not in LOG_STATUSES:
            return False, "unknown log status", None
        raw_request = payload.get("requestId")
        request_id: int | None = None
        if raw_request is not None:
            request_id = _positive_int(raw_request)
            if request_id is None:
                return False, "requestId must be a positive integer", None
        with self._lock:
            jobs = self._jobs_for(evse_id)
            active = next((job for job in jobs if job["status"] in ACTIVE_JOB_STATUSES), None)
            if status == "Idle":
                if active is not None:
                    return False, "log upload still in progress", None
                if request_id is not None and not any(job["requestId"] == request_id for job in jobs):
                    return False, "unknown log request id", None
                return True, "", None
            if request_id is None:
                return False, "requestId is required for log status updates", None
            job = next((item for item in jobs if item["requestId"] == request_id), None)
            if job is None:
                return False, "unknown log request id", None
            current = job["status"]
            if current not in ACTIVE_JOB_STATUSES:
                if current == "AcceptedCanceled" and status == "AcceptedCanceled":
                    return True, "", _public(job)
                return False, "log request already completed", None
            if status not in TRANSITIONS.get(current, ()):
                return False, f"invalid log status transition {current} -> {status}", None
            job["status"] = status
            job["updatedAt"] = _iso(now)
            if status not in ACTIVE_JOB_STATUSES:
                job["completedAt"] = _iso(now)
            return True, "", _public(job)

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        del now_ts
        with self._lock:
            jobs = [_public(job) for job in self._jobs_for(evse_id)]
        active = next((job for job in jobs if job["active"]), None)
        return {"active": active, "count": len(jobs), "jobs": jobs}


def handle_log_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP log action and return a serialized CALLRESULT/CALLERROR."""
    store = get_log_store(core)
    if action == "GetLog":
        status, job, reason = store.request_log(evse_id, payload)
        if status == "Rejected" or job is None:
            core.log_ocpp(evse_id, "GetLog", {"status": "Rejected", "reason": reason})
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 GetLog rejected ({reason}).")
            return json.dumps([3, unique_id, {"status": "Rejected"}])
        core.log_ocpp(
            evse_id,
            "GetLog",
            {
                "status": status,
                "requestId": job["requestId"],
                "logType": job["logType"],
                "remoteLocation": job["remoteLocation"],
                "filename": job["filename"],
                "canceledRequestId": job["canceledRequestId"],
            },
        )
        if job["canceledRequestId"] is not None:
            core.add_alert(
                "warning",
                evse_id,
                f"OCPP 2.0.1 GetLog canceled previous request {job['canceledRequestId']}.",
            )
        core.add_alert(
            "info", evse_id, f"OCPP 2.0.1 GetLog accepted (request {job['requestId']}, {job['logType']})."
        )
        return json.dumps([3, unique_id, {"status": status, "filename": job["filename"]}])

    if action == "LogStatusNotification":
        ok, error, job = store.apply_status(evse_id, payload)
        if not ok:
            core.log_ocpp(
                evse_id,
                "LogStatusNotification",
                {"status": payload.get("status") if isinstance(payload, dict) else None, "reason": error},
            )
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 log status rejected ({error}).")
            return json.dumps([4, unique_id, "FormationViolation", error, {}])
        raw_status = payload.get("status") if isinstance(payload, dict) else None
        raw_request = payload.get("requestId") if isinstance(payload, dict) else None
        request_id = job["requestId"] if job is not None else raw_request
        core.log_ocpp(evse_id, "LogStatusNotification", {"status": raw_status, "requestId": request_id})
        if raw_status == "Idle":
            core.add_alert("info", evse_id, "OCPP 2.0.1 log upload idle.")
        elif job is not None:
            level = "info" if raw_status in ("Uploading", "Uploaded") else "warning"
            core.add_alert(
                level, evse_id, f"OCPP 2.0.1 log upload {job['status']} (request {job['requestId']})."
            )
        return json.dumps([3, unique_id, {}])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


def get_log_store(core: Any) -> LogStore:
    """Return the per-core log upload store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = LogStore()
            _STORES[core] = store
        return store
