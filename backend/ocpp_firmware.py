"""OCPP 2.0.1 signed firmware update lifecycle (UpdateFirmware / FirmwareStatusNotification).

The adapter verifies every firmware manifest before a download is scheduled:

* ``version`` must be a numeric dotted version (``v3.96.0`` / ``3.96.0``);
* ``location`` must be an HTTP(S) URL with no control characters (max 512 chars);
* ``sha256`` must be a 64-char hex digest and the manifest signature is an HMAC-SHA256
  over ``version|sha256|location`` (``GRIDBALANCE_OCPP_SECRET``);
* downgrades and reinstalling the same version are rejected unless ``allowDowngrade`` is
  explicitly true.

``FirmwareStatusNotification`` drives the per-EVSE state machine (Idle, Downloading,
Downloaded, SignatureVerified, Installing, InstallRebooting, Installed, failure states).
``Installed`` re-verifies the pending signature, advances ``currentVersion`` and emits a
bounded history record; failure states clear the pending update without touching the
running version.
"""

from __future__ import annotations

import re
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

from backend.ocpp_security import verify_firmware_signature

DEFAULT_FIRMWARE_VERSION = "v3.32.0"
FIRMWARE_STATUSES = (
    "Idle",
    "Downloading",
    "Downloaded",
    "DownloadFailed",
    "DownloadScheduled",
    "DownloadPaused",
    "Installing",
    "Installed",
    "InstallationFailed",
    "InstallRebooting",
    "InstallScheduled",
    "InstallVerificationFailed",
    "InvalidSignature",
    "SignatureVerified",
)
FIRMWARE_FAILURE_STATUSES = (
    "DownloadFailed",
    "InstallationFailed",
    "InstallVerificationFailed",
    "InvalidSignature",
)
MAX_HISTORY = 20
MAX_LOCATION_LEN = 512
MAX_VERSION_LEN = 32
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_VERSION_RE = re.compile(r"^\d+(?:\.\d+){0,3}$")
_STORES: weakref.WeakKeyDictionary[object, "FirmwareStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def parse_version(raw: Any) -> tuple[int, int, int, int] | None:
    """Parse a dotted firmware version (optional ``v`` prefix) into a 4-part tuple."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > MAX_VERSION_LEN:
        return None
    body = text[1:] if text[0] in ("v", "V") else text
    if not _VERSION_RE.fullmatch(body):
        return None
    parts = [int(p) for p in body.split(".")]
    parts.extend([0] * (4 - len(parts)))
    return (parts[0], parts[1], parts[2], parts[3])


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def validate_update(
    payload: Any,
    current_version: str,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Validate an OCPP ``UpdateFirmware`` payload and return a normalised manifest."""
    if not isinstance(payload, dict):
        return False, "payload must be an object", None
    raw_firmware = payload.get("firmware")
    firmware: dict[str, Any] = raw_firmware if isinstance(raw_firmware, dict) else {}
    location = firmware.get("location", payload.get("location"))
    version_raw = (
        firmware.get("version")
        or firmware.get("firmwareVersion")
        or payload.get("version")
        or payload.get("firmwareVersion")
    )
    sha_raw = firmware.get("sha256") or firmware.get("checksum") or payload.get("sha256") or payload.get("checksum")
    signature = firmware.get("signature", payload.get("signature"))
    allow_downgrade = firmware.get("allowDowngrade", payload.get("allowDowngrade", False)) is True

    if not isinstance(location, str) or not location.strip():
        return False, "firmware location is required", None
    location = location.strip()
    if len(location) > MAX_LOCATION_LEN:
        return False, f"firmware location exceeds {MAX_LOCATION_LEN} chars", None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in location):
        return False, "firmware location contains control characters", None
    if not location.lower().startswith(("http://", "https://")):
        return False, "firmware location must be an http(s) URL", None

    candidate = parse_version(version_raw)
    if candidate is None:
        return False, "firmware version must be a dotted numeric version", None
    version = str(version_raw).strip()
    current = parse_version(current_version) or (0, 0, 0, 0)
    if candidate == current:
        return False, f"firmware {version} is already installed", None
    if candidate < current and not allow_downgrade:
        return False, f"firmware downgrade {current_version} -> {version} is not allowed", None

    if not isinstance(sha_raw, str) or not _SHA256_RE.fullmatch(sha_raw.strip()):
        return False, "firmware sha256 must be 64 hex characters", None
    sha256_hex = sha_raw.strip().lower()
    if not verify_firmware_signature(version, sha256_hex, location, signature):
        return False, "firmware signature verification failed", None

    for time_field in ("retrieveDateTime", "installDateTime"):
        if firmware.get(time_field) is not None:
            if _parse_iso(firmware.get(time_field)) is None:
                return False, f"firmware {time_field} must be an ISO-8601 timestamp", None

    manifest: dict[str, Any] = {
        "version": version,
        "location": location,
        "sha256": sha256_hex,
        "signature": str(signature).lower(),
        "requestId": payload.get("requestId"),
        "retries": payload.get("retries", firmware.get("retries")),
    }
    return True, "", manifest


class FirmwareStore:
    """Per-EVSE firmware version, pending update and bounded status history."""

    def __init__(self, default_version: str = DEFAULT_FIRMWARE_VERSION) -> None:
        self._default_version = default_version
        self._states: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def _state(self, evse_id: str) -> dict[str, Any]:
        state = self._states.get(evse_id)
        if state is None:
            state = {
                "currentVersion": self._default_version,
                "status": "Idle",
                "pending": None,
                "history": [],
                "updatedAt": None,
            }
            self._states[evse_id] = state
        return state

    def _record(self, state: dict[str, Any], version: str, status: str, reason: str, ts: float) -> None:
        state["updatedAt"] = _iso(ts)
        history = state["history"]
        history.append({"timestamp": _iso(ts), "version": version, "status": status, "reason": reason})
        if len(history) > MAX_HISTORY:
            del history[: len(history) - MAX_HISTORY]

    def schedule_update(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, str, dict[str, Any] | None]:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            state = self._state(evse_id)
            ok, reason, manifest = validate_update(payload, str(state["currentVersion"]))
            if not ok or manifest is None:
                self._record(state, str(state["currentVersion"]), "Rejected", reason, now)
                return "Rejected", reason, None
            state["pending"] = manifest
            state["status"] = "Downloading"
            self._record(state, str(manifest["version"]), "UpdateFirmware", "Accepted", now)
            return "Accepted", "", manifest

    def apply_status(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[bool, str]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return False, "payload must be an object"
        status = payload.get("status")
        if not isinstance(status, str) or status not in FIRMWARE_STATUSES:
            return False, "unknown firmware status"
        with self._lock:
            state = self._state(evse_id)
            pending = state.get("pending")
            pending_manifest = pending if isinstance(pending, dict) else None
            if status == "Installed":
                if pending_manifest is None:
                    self._record(state, str(state["currentVersion"]), "Rejected", "no pending firmware update", now)
                    return False, "no pending firmware update"
                valid = verify_firmware_signature(
                    str(pending_manifest["version"]),
                    str(pending_manifest["sha256"]),
                    str(pending_manifest["location"]),
                    pending_manifest.get("signature"),
                )
                if not valid:
                    state["pending"] = None
                    state["status"] = "InvalidSignature"
                    self._record(state, str(pending_manifest["version"]), "InvalidSignature", "signature re-verification failed", now)
                    return True, "InvalidSignature"
                state["currentVersion"] = str(pending_manifest["version"])
                state["pending"] = None
                state["status"] = "Installed"
                self._record(state, str(state["currentVersion"]), "Installed", "firmware installed", now)
                return True, ""
            if status in FIRMWARE_FAILURE_STATUSES:
                version = str(pending_manifest["version"]) if pending_manifest is not None else str(state["currentVersion"])
                state["pending"] = None
                state["status"] = status
                self._record(state, version, status, "firmware update failed", now)
                return True, ""
            version = str(pending_manifest["version"]) if pending_manifest is not None else str(state["currentVersion"])
            state["status"] = status
            self._record(state, version, status, "firmware status update", now)
            return True, ""

    def current_version(self, evse_id: str) -> str:
        with self._lock:
            return str(self._state(evse_id)["currentVersion"])

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        del now_ts
        with self._lock:
            state = self._state(evse_id)
            return {
                "currentVersion": state["currentVersion"],
                "status": state["status"],
                "pending": dict(state["pending"]) if isinstance(state.get("pending"), dict) else None,
                "history": [dict(item) for item in state["history"]],
                "updatedAt": state["updatedAt"],
            }


def get_firmware_store(core: Any) -> FirmwareStore:
    """Return the per-core firmware store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = FirmwareStore()
            _STORES[core] = store
        return store
