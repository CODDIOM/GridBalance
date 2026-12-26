"""OCPP 2.0.1 network profile management (SetNetworkProfile).

``SetNetworkProfile`` validates a ``NetworkConnectionProfile`` before storing it per EVSE:

* ``configurationSlot`` is an integer in 1..32 and ``connectionData`` is required.
* ``ocppVersion`` (``OCPP16`` / ``OCPP20``), ``ocppInterface`` (``Wired0``-``Wired3`` /
  ``Wireless0``-``Wireless3``) and ``ocppTransport`` (``JSON`` / ``SOAP``) are whitelisted.
* ``ocppCsmsUrl`` must be a credential-free ``ws://`` or ``wss://`` URL (≤512 chars, valid
  host/port, no whitespace or control characters), ``messageTimeout`` is bounded to 1–300 s
  and ``securityProfile`` to 0–3.
* Optional ``identity`` (≤64 safe chars), ``basicAuth`` (userName/password) and ``vpn``
  (server/user/group/password/key) are validated but secrets are never stored or logged —
  only ``passwordSet`` / ``keySet`` flags are exposed.
* Malformed requests return ``FormationViolation`` CALLERRORs. Each EVSE stores up to 16
  profiles (1..32 slots) and a bounded 50-entry update history with monotonic sequences;
  ``summary`` feeds the OCPP 2.0.1 device model with ``slotCount``, ``activeSlot``,
  ``slots``, ``count``, ``last`` and newest-first ``history``.
"""

from __future__ import annotations

import json
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

NETWORK_ACTIONS = ("SetNetworkProfile",)
OCPP_VERSIONS = ("OCPP16", "OCPP20")
OCPP_INTERFACES = ("Wired0", "Wired1", "Wired2", "Wired3", "Wireless0", "Wireless1", "Wireless2", "Wireless3")
OCPP_TRANSPORTS = ("JSON", "SOAP")
MAX_PROFILES_PER_EVSE = 16
MAX_HISTORY_PER_EVSE = 50
MIN_SLOT = 1
MAX_SLOT = 32
MIN_TIMEOUT_S = 1
MAX_TIMEOUT_S = 300
MIN_SECURITY_PROFILE = 0
MAX_SECURITY_PROFILE = 3
MAX_URL_LEN = 512
MAX_IDENTITY_LEN = 64
MAX_CREDENTIAL_LEN = 64
MAX_VPN_SERVER_LEN = 128
_STORES: weakref.WeakKeyDictionary[object, "NetworkProfileStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _has_control(text: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _bounded_int(raw: Any, minimum: int, maximum: int) -> int | None:
    if isinstance(raw, bool) or not isinstance(raw, int) or not minimum <= raw <= maximum:
        return None
    return raw


def _safe_text(raw: Any, max_len: int) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > max_len or _has_control(text):
        return None
    return text


def _validate_csms_url(raw: Any) -> tuple[str | None, str]:
    if not isinstance(raw, str):
        return None, "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"
    text = raw.strip()
    invalid = "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"
    if not text or len(text) > MAX_URL_LEN or _has_control(text) or any(ch.isspace() for ch in text):
        return None, invalid
    try:
        parsed = urlsplit(text)
        _ = parsed.port
    except ValueError:
        return None, invalid
    if parsed.scheme.lower() not in ("ws", "wss"):
        return None, invalid
    if not parsed.hostname:
        return None, invalid
    if parsed.username is not None or parsed.password is not None:
        return None, invalid
    return text, ""


def _validate_basic_auth(raw: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "connectionData.basicAuth must be an object"
    username = _safe_text(raw.get("userName"), MAX_CREDENTIAL_LEN)
    if username is None:
        return None, f"connectionData.basicAuth.userName must be 1-{MAX_CREDENTIAL_LEN} safe characters"
    if _safe_text(raw.get("password"), MAX_CREDENTIAL_LEN) is None:
        return None, f"connectionData.basicAuth.password must be 1-{MAX_CREDENTIAL_LEN} safe characters"
    return {"userName": username, "passwordSet": True}, ""


def _validate_vpn(raw: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "connectionData.vpn must be an object"
    server = _safe_text(raw.get("server"), MAX_VPN_SERVER_LEN)
    if server is None:
        return None, f"connectionData.vpn.server must be 1-{MAX_VPN_SERVER_LEN} safe characters"
    optional_fields: dict[str, str | None] = {"user": None, "group": None}
    for key in ("user", "group"):
        if raw.get(key) is not None:
            value = _safe_text(raw.get(key), MAX_CREDENTIAL_LEN)
            if value is None:
                return None, f"connectionData.vpn.{key} must be 1-{MAX_CREDENTIAL_LEN} safe characters"
            optional_fields[key] = value
    password_set = False
    if raw.get("password") is not None:
        if _safe_text(raw.get("password"), MAX_CREDENTIAL_LEN) is None:
            return None, f"connectionData.vpn.password must be 1-{MAX_CREDENTIAL_LEN} safe characters"
        password_set = True
    key_set = False
    if raw.get("key") is not None:
        if _safe_text(raw.get("key"), MAX_CREDENTIAL_LEN) is None:
            return None, f"connectionData.vpn.key must be 1-{MAX_CREDENTIAL_LEN} safe characters"
        key_set = True
    return (
        {
            "server": server,
            "user": optional_fields["user"],
            "group": optional_fields["group"],
            "passwordSet": password_set,
            "keySet": key_set,
        },
        "",
    )


def _validate_connection_data(raw: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(raw, dict):
        return None, "connectionData must be an object"
    version = raw.get("ocppVersion")
    if version not in OCPP_VERSIONS:
        return None, "connectionData.ocppVersion must be OCPP16 or OCPP20"
    interface = raw.get("ocppInterface")
    if interface not in OCPP_INTERFACES:
        return None, "connectionData.ocppInterface is invalid"
    transport = raw.get("ocppTransport")
    if transport not in OCPP_TRANSPORTS:
        return None, "connectionData.ocppTransport must be JSON or SOAP"
    url, url_error = _validate_csms_url(raw.get("ocppCsmsUrl"))
    if url is None:
        return None, url_error
    timeout = _bounded_int(raw.get("messageTimeout"), MIN_TIMEOUT_S, MAX_TIMEOUT_S)
    if timeout is None:
        return None, f"connectionData.messageTimeout must be an integer between {MIN_TIMEOUT_S} and {MAX_TIMEOUT_S}"
    security_profile = _bounded_int(raw.get("securityProfile"), MIN_SECURITY_PROFILE, MAX_SECURITY_PROFILE)
    if security_profile is None:
        return (
            None,
            f"connectionData.securityProfile must be an integer between {MIN_SECURITY_PROFILE} and {MAX_SECURITY_PROFILE}",
        )
    identity: str | None = None
    if raw.get("identity") is not None:
        identity = _safe_text(raw.get("identity"), MAX_IDENTITY_LEN)
        if identity is None:
            return None, f"connectionData.identity must be 1-{MAX_IDENTITY_LEN} safe characters"
    basic_auth: dict[str, Any] | None = None
    if raw.get("basicAuth") is not None:
        basic_auth, auth_error = _validate_basic_auth(raw.get("basicAuth"))
        if basic_auth is None:
            return None, auth_error
    vpn: dict[str, Any] | None = None
    if raw.get("vpn") is not None:
        vpn, vpn_error = _validate_vpn(raw.get("vpn"))
        if vpn is None:
            return None, vpn_error
    return (
        {
            "ocppVersion": version,
            "ocppInterface": interface,
            "ocppTransport": transport,
            "ocppCsmsUrl": url,
            "messageTimeout": timeout,
            "securityProfile": security_profile,
            "identity": identity,
            "basicAuth": basic_auth,
            "vpn": vpn,
        },
        "",
    )


def _validate_payload(payload: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    slot = _bounded_int(payload.get("configurationSlot"), MIN_SLOT, MAX_SLOT)
    if slot is None:
        return None, f"configurationSlot must be an integer between {MIN_SLOT} and {MAX_SLOT}"
    profile, reason = _validate_connection_data(payload.get("connectionData"))
    if profile is None:
        return None, reason
    return {"configurationSlot": slot, **profile}, ""


def _profile_fields(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "configurationSlot": record["configurationSlot"],
        "ocppVersion": record["ocppVersion"],
        "ocppInterface": record["ocppInterface"],
        "ocppTransport": record["ocppTransport"],
        "ocppCsmsUrl": record["ocppCsmsUrl"],
        "messageTimeout": record["messageTimeout"],
        "securityProfile": record["securityProfile"],
        "identity": record["identity"],
        "basicAuth": record["basicAuth"],
        "vpn": record["vpn"],
    }


def _slot_public(record: dict[str, Any]) -> dict[str, Any]:
    return {**_profile_fields(record), "updatedAt": record["updatedAt"]}


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "sequence": record["sequence"],
        "replaced": record["replaced"],
        **_profile_fields(record),
        "timestamp": record["updatedAt"],
    }


class NetworkProfileStore:
    """Per-EVSE network profile slots with bounded update history."""

    def __init__(self) -> None:
        self._profiles: dict[str, dict[int, dict[str, Any]]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._sequences: dict[str, int] = {}
        self._lock = threading.RLock()

    def set_profile(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, dict[str, Any] | None, str]:
        now = time.time() if now_ts is None else float(now_ts)
        fields, reason = _validate_payload(payload)
        if fields is None:
            return "Invalid", None, reason
        slot = fields["configurationSlot"]
        with self._lock:
            profiles = self._profiles.setdefault(evse_id, {})
            replaced = slot in profiles
            if not replaced and len(profiles) >= MAX_PROFILES_PER_EVSE:
                return "Rejected", None, f"network profile capacity ({MAX_PROFILES_PER_EVSE} slots) reached"
            sequence = self._sequences.get(evse_id, 0) + 1
            self._sequences[evse_id] = sequence
            record = {
                "sequence": sequence,
                "replaced": replaced,
                **fields,
                "updatedAt": _iso(now),
            }
            profiles[slot] = record
            history = self._history.setdefault(evse_id, [])
            history.append(record)
            if len(history) > MAX_HISTORY_PER_EVSE:
                del history[: len(history) - MAX_HISTORY_PER_EVSE]
            public = _public(record)
        return "Accepted", public, ""

    def summary(self, evse_id: str) -> dict[str, Any]:
        with self._lock:
            profiles = dict(self._profiles.get(evse_id, {}))
            history = [_public(record) for record in self._history.get(evse_id, [])]
        slots = [_slot_public(profiles[slot]) for slot in sorted(profiles)]
        return {
            "slotCount": len(slots),
            "activeSlot": 1 if 1 in profiles else None,
            "slots": slots,
            "count": len(history),
            "last": history[-1] if history else None,
            "history": list(reversed(history)),
        }


def handle_network_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: Any,
    core: Any,
) -> str:
    """Process an OCPP network profile action and return a serialized CALLRESULT/CALLERROR."""
    if action != "SetNetworkProfile":
        return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])
    store = get_network_store(core)
    status, record, reason = store.set_profile(evse_id, payload)
    if status == "Invalid":
        core.log_ocpp(evse_id, "SetNetworkProfile", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 SetNetworkProfile rejected ({reason}).")
        return json.dumps([4, unique_id, "FormationViolation", reason, {}])
    if status == "Rejected" or record is None:
        core.log_ocpp(evse_id, "SetNetworkProfile", {"status": "Rejected", "reason": reason})
        core.add_alert("warning", evse_id, f"OCPP 2.0.1 SetNetworkProfile rejected ({reason}).")
        return json.dumps([3, unique_id, {"status": "Rejected"}])
    core.log_ocpp(
        evse_id,
        "SetNetworkProfile",
        {
            "status": "Accepted",
            "configurationSlot": record["configurationSlot"],
            "replaced": record["replaced"],
            "ocppVersion": record["ocppVersion"],
            "ocppInterface": record["ocppInterface"],
            "ocppTransport": record["ocppTransport"],
            "securityProfile": record["securityProfile"],
        },
    )
    level = "warning" if record["securityProfile"] == 0 else "info"
    core.add_alert(
        level,
        evse_id,
        f"OCPP 2.0.1 SetNetworkProfile accepted (slot {record['configurationSlot']}, {record['ocppVersion']}).",
    )
    return json.dumps([3, unique_id, {"status": "Accepted"}])


def get_network_store(core: Any) -> NetworkProfileStore:
    """Return the per-core network profile store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = NetworkProfileStore()
            _STORES[core] = store
        return store
