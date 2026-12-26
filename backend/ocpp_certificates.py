"""OCPP 2.0.1 certificate lifecycle (InstallCertificate / DeleteCertificate / GetInstalledCertificateIds / CertificateSigned).

Certificates are the HMAC-SHA256 signed JSON documents minted by ``SignCertificate`` and
``Get15118EVCertificate`` in :mod:`backend.ocpp_security`. The store:

* verifies integrity, signature and validity window with ``verify_certificate`` on every
  install (and re-validates each certificate of a ``CertificateSigned`` chain);
* enforces a supported certificate type, a 8192-byte payload bound, a 3-certificate chain
  bound and an 8-certificate per-EVSE store bound;
* computes the OCPP ``certificateHashData`` (SHA-256 over the canonical certificate JSON) and
  supports hash/type filtered listing, deletion and an expired flag for the device model.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import weakref
from datetime import datetime, timezone
from typing import Any

from backend.ocpp_security import verify_certificate

CERTIFICATE_ACTIONS = (
    "InstallCertificate",
    "DeleteCertificate",
    "GetInstalledCertificateIds",
    "CertificateSigned",
)
SUPPORTED_CERT_TYPES = (
    "ChargingStationCertificate",
    "V2GChargingStationCertificate",
    "ContractCertificate",
    "V2GCertificateChain",
    "CSMSRootCertificate",
    "V2GRootCertificate",
    "MORootCertificate",
    "ManufacturerRootCertificate",
)
MAX_CERTIFICATES = 8
MAX_CERTIFICATE_BYTES = 8192
MAX_CHAIN_LEN = 3
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_STORES: weakref.WeakKeyDictionary[object, "CertificateStore"] = weakref.WeakKeyDictionary()
_STORES_LOCK = threading.Lock()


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


def canonical_certificate(cert: dict[str, Any]) -> str:
    return json.dumps(cert, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def certificate_hash(cert: dict[str, Any]) -> dict[str, str]:
    """Return OCPP ``certificateHashData`` for a parsed certificate object."""
    digest = hashlib.sha256(canonical_certificate(cert).encode("utf-8")).hexdigest()
    return {"hashAlgorithm": "SHA256", "hash": digest}


def parse_certificate(raw: Any) -> tuple[dict[str, Any] | None, str]:
    """Parse a certificate JSON string with size and control-character guards."""
    if not isinstance(raw, str) or not raw.strip():
        return None, "certificate is required"
    if len(raw) > MAX_CERTIFICATE_BYTES:
        return None, f"certificate exceeds {MAX_CERTIFICATE_BYTES} chars"
    if any(ord(ch) < 32 and ch not in "\r\n\t" for ch in raw):
        return None, "certificate contains control characters"
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None, "certificate is not valid JSON"
    if not isinstance(parsed, dict):
        return None, "certificate must be a JSON object"
    return parsed, ""


def _validate_certificate(
    raw: Any,
    requested_type: Any,
    now_ts: float,
) -> tuple[dict[str, Any] | None, str]:
    """Return ``(certificate, reason)`` after signature, validity and type checks."""
    cert, error = parse_certificate(raw)
    if cert is None:
        return None, error
    if not verify_certificate(cert, now=now_ts):
        return None, "certificate signature or validity window invalid"
    cert_type = cert.get("certificateType")
    if not isinstance(cert_type, str) or cert_type not in SUPPORTED_CERT_TYPES:
        return None, "unsupported certificate type"
    if requested_type is not None:
        if not isinstance(requested_type, str) or requested_type not in SUPPORTED_CERT_TYPES:
            return None, "unsupported certificate type"
        if requested_type != cert_type:
            return None, "certificate type mismatch"
    return cert, ""


class CertificateStore:
    """Per-EVSE installed certificate table with bounded capacity and hash lookups."""

    def __init__(self) -> None:
        self._installed: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def _records(self, evse_id: str) -> list[dict[str, Any]]:
        return self._installed.setdefault(evse_id, [])

    @staticmethod
    def _record(cert: dict[str, Any], now_ts: float) -> dict[str, Any]:
        digest = certificate_hash(cert)
        return {
            "hash": digest["hash"],
            "hashAlgorithm": "SHA256",
            "certificate": canonical_certificate(cert),
            "serial": str(cert["serial"]),
            "subject": str(cert["subject"]),
            "issuer": str(cert["issuer"]),
            "certificateType": str(cert["certificateType"]),
            "notBefore": cert["notBefore"],
            "notAfter": cert["notAfter"],
            "installedAt": _iso(now_ts),
        }

    def install(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, str, dict[str, Any] | None]:
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Failed", "payload must be an object", None
        raw_cert = payload.get("certificate")
        requested = payload.get("certificateType")
        cert, reason = _validate_certificate(raw_cert, requested, now)
        if cert is None:
            return "Rejected", reason, None
        record = self._record(cert, now)
        with self._lock:
            records = self._records(evse_id)
            for existing in records:
                if existing["hash"] == record["hash"]:
                    existing["installedAt"] = record["installedAt"]
                    return "Accepted", "", dict(existing)
            if len(records) >= MAX_CERTIFICATES:
                return "Rejected", f"certificate store limit ({MAX_CERTIFICATES}) reached", None
            records.append(record)
            return "Accepted", "", dict(record)

    def install_chain(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, str, dict[str, Any] | None]:
        """Handle ``CertificateSigned``: install a verified 1..3 certificate chain atomically."""
        now = time.time() if now_ts is None else float(now_ts)
        if not isinstance(payload, dict):
            return "Rejected", "payload must be an object", None
        chain_raw = payload.get("certificateChain")
        requested = payload.get("certificateType")
        if not isinstance(chain_raw, str) or not chain_raw.strip():
            return "Rejected", "certificateChain is required", None
        if len(chain_raw) > MAX_CERTIFICATE_BYTES * MAX_CHAIN_LEN:
            return "Rejected", "certificateChain is too large", None
        try:
            parsed = json.loads(chain_raw)
        except (json.JSONDecodeError, TypeError, ValueError):
            return "Rejected", "certificateChain is not valid JSON", None
        items = parsed if isinstance(parsed, list) else [parsed]
        if not items or len(items) > MAX_CHAIN_LEN:
            return "Rejected", f"certificateChain must contain 1..{MAX_CHAIN_LEN} certificates", None
        certs: list[dict[str, Any]] = []
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                return "Rejected", "certificateChain entries must be JSON objects", None
            leaf_type = requested if index == len(items) - 1 else None
            cert, reason = _validate_certificate(canonical_certificate(item), leaf_type, now)
            if cert is None:
                return "Rejected", reason, None
            certs.append(cert)
        prepared = [self._record(cert, now) for cert in certs]
        with self._lock:
            records = self._records(evse_id)
            known = {existing["hash"] for existing in records}
            additions = [record for record in prepared if record["hash"] not in known]
            if len(records) + len(additions) > MAX_CERTIFICATES:
                return "Rejected", f"certificate store limit ({MAX_CERTIFICATES}) reached", None
            for record in prepared:
                match = next((existing for existing in records if existing["hash"] == record["hash"]), None)
                if match is not None:
                    match["installedAt"] = record["installedAt"]
                else:
                    records.append(record)
            return "Accepted", "", dict(prepared[-1])

    def delete(
        self,
        evse_id: str,
        payload: Any,
        now_ts: float | None = None,
    ) -> tuple[str, str, dict[str, Any] | None]:
        del now_ts
        if not isinstance(payload, dict):
            return "Failed", "payload must be an object", None
        raw = payload.get("certificateHashData")
        if not isinstance(raw, dict):
            return "Failed", "certificateHashData is required", None
        if raw.get("hashAlgorithm") != "SHA256":
            return "Failed", "unsupported hashAlgorithm", None
        digest = raw.get("hash")
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest.strip()):
            return "Failed", "hash must be a 64-character hex SHA-256", None
        target = digest.strip().lower()
        with self._lock:
            records = self._records(evse_id)
            for index, record in enumerate(records):
                if record["hash"] == target:
                    return "Accepted", "", dict(records.pop(index))
            return "NotFound", "unknown certificate hash", None

    def list_installed(
        self,
        evse_id: str,
        payload: Any = None,
        now_ts: float | None = None,
    ) -> tuple[str, str, list[dict[str, str]]]:
        del now_ts
        types_filter: list[str] | None = None
        if payload is not None:
            if not isinstance(payload, dict):
                return "Invalid", "payload must be an object", []
            raw_types = payload.get("certificateType")
            if raw_types is not None:
                if isinstance(raw_types, str):
                    raw_types = [raw_types]
                if (
                    not isinstance(raw_types, list)
                    or not raw_types
                    or not all(isinstance(t, str) and t in SUPPORTED_CERT_TYPES for t in raw_types)
                ):
                    return "Invalid", "certificateType filter is invalid", []
                types_filter = list(raw_types)
        with self._lock:
            records = [dict(record) for record in self._records(evse_id)]
        if types_filter is not None:
            records = [record for record in records if record["certificateType"] in types_filter]
        if not records:
            return "NotFound", "", []
        hashes = [{"hashAlgorithm": record["hashAlgorithm"], "hash": record["hash"]} for record in records]
        return "Accepted", "", hashes

    def summary(self, evse_id: str, now_ts: float | None = None) -> dict[str, Any]:
        now = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            records = [dict(record) for record in self._records(evse_id)]
        certificates: list[dict[str, Any]] = []
        for record in records:
            expiry = _parse_iso(record["notAfter"])
            certificates.append(
                {
                    "hash": record["hash"],
                    "hashAlgorithm": record["hashAlgorithm"],
                    "serial": record["serial"],
                    "subject": record["subject"],
                    "issuer": record["issuer"],
                    "certificateType": record["certificateType"],
                    "notBefore": record["notBefore"],
                    "notAfter": record["notAfter"],
                    "installedAt": record["installedAt"],
                    "expired": bool(expiry is not None and expiry <= now),
                }
            )
        return {"installed": len(certificates), "certificates": certificates}


def handle_certificate_action(
    evse_id: str,
    unique_id: str,
    action: str,
    payload: dict[str, Any],
    core: Any,
) -> str:
    """Process an OCPP certificate action and return a serialized CALLRESULT/CALLERROR."""
    store = get_certificate_store(core)
    if action == "InstallCertificate":
        status, reason, record = store.install(evse_id, payload)
        core.log_ocpp(
            evse_id,
            "InstallCertificate",
            {
                "status": status,
                "reason": reason,
                "serial": record["serial"] if record else None,
                "type": record["certificateType"] if record else None,
            },
        )
        if status == "Accepted" and record is not None:
            core.add_alert(
                "info",
                evse_id,
                f"OCPP 2.0.1 InstallCertificate accepted (serial {record['serial']}, type {record['certificateType']}).",
            )
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 InstallCertificate rejected ({reason}).")
        return json.dumps([3, unique_id, {"status": status}])

    if action == "DeleteCertificate":
        status, reason, removed = store.delete(evse_id, payload)
        core.log_ocpp(
            evse_id,
            "DeleteCertificate",
            {"status": status, "reason": reason, "serial": removed["serial"] if removed else None},
        )
        if status == "Accepted" and removed is not None:
            core.add_alert("info", evse_id, f"OCPP 2.0.1 certificate deleted (serial {removed['serial']}).")
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 DeleteCertificate rejected ({reason}).")
        return json.dumps([3, unique_id, {"status": status}])

    if action == "GetInstalledCertificateIds":
        status, reason, hashes = store.list_installed(evse_id, payload)
        core.log_ocpp(
            evse_id,
            "GetInstalledCertificateIds",
            {"status": status, "count": len(hashes), "reason": reason},
        )
        if status == "Invalid":
            return json.dumps([4, unique_id, "FormationViolation", reason, {}])
        return json.dumps([3, unique_id, {"status": status, "certificateHashData": hashes}])

    if action == "CertificateSigned":
        status, reason, record = store.install_chain(evse_id, payload)
        core.log_ocpp(
            evse_id,
            "CertificateSigned",
            {"status": status, "reason": reason, "serial": record["serial"] if record else None},
        )
        if status == "Accepted" and record is not None:
            core.add_alert("info", evse_id, f"OCPP 2.0.1 CertificateSigned accepted (serial {record['serial']}).")
        else:
            core.add_alert("warning", evse_id, f"OCPP 2.0.1 CertificateSigned rejected ({reason}).")
        return json.dumps([3, unique_id, {"status": status}])

    return json.dumps([4, unique_id, "NotImplemented", f"Action '{action}' is not supported", {}])


def get_certificate_store(core: Any) -> CertificateStore:
    """Return the per-core certificate store."""
    with _STORES_LOCK:
        store = _STORES.get(core)
        if store is None:
            store = CertificateStore()
            _STORES[core] = store
        return store
