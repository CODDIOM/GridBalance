"""OCPP 2.0.1 Security Profile 2 primitives: CSR validation, signed certificates, frame signatures and replay guard.

Everything here is software-only and deterministic: certificates and OCPP CALL frames are
signed with HMAC-SHA256 using ``GRIDBALANCE_OCPP_SECRET`` (falling back to the control-core
JWT/API secret), so a station or an operator can verify integrity and freshness without any
external PKI or hardware security module.
"""

from __future__ import annotations

import calendar
import hashlib
import hmac
import json
import math
import os
import secrets
import threading
import time
from typing import Any

_PROCESS_SECRET = secrets.token_hex(32)
FRAME_MAX_SKEW_S = 300.0
REPLAY_TTL_S = 300.0
REPLAY_MAX_PER_EVSE = 512
_CERT_VALIDITY_S = 86400
_CERT_FIELDS = (
    "serial",
    "issuer",
    "subject",
    "certificateType",
    "csrSha256",
    "notBefore",
    "notAfter",
    "signatureAlgorithm",
)
_PEM_BEGIN = "-----BEGINCERTIFICATEREQUEST-----"
_PEM_END = "-----ENDCERTIFICATEREQUEST-----"


def _security_secret() -> bytes:
    raw = (
        os.getenv("GRIDBALANCE_OCPP_SECRET")
        or os.getenv("GRIDBALANCE_JWT_SECRET")
        or os.getenv("GRIDBALANCE_API_KEY")
        or _PROCESS_SECRET
    )
    return raw.encode("utf-8")


def require_signed_frames() -> bool:
    """True when ``GRIDBALANCE_OCPP_REQUIRE_SIGNED=1`` rejects unsigned CALL frames."""
    return os.getenv("GRIDBALANCE_OCPP_REQUIRE_SIGNED", "").strip().lower() in ("1", "true", "yes", "on")


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _parse_iso(raw: Any) -> float | None:
    if not isinstance(raw, str):
        return None
    try:
        return float(calendar.timegm(time.strptime(raw, "%Y-%m-%dT%H:%M:%SZ")))
    except (TypeError, ValueError):
        return None


def validate_csr(csr: Any) -> tuple[bool, str]:
    """Validate a charging-station CSR (PEM or bare base64). Returns ``(ok, reason)``."""
    if not isinstance(csr, str):
        return False, "CSR must be a string"
    if len(csr) > 8192:
        return False, "CSR exceeds 8192 bytes"
    if any(ord(ch) < 32 and ch not in "\r\n\t" for ch in csr):
        return False, "CSR contains control characters"
    compact = "".join(csr.split())
    body = compact.replace(_PEM_BEGIN, "").replace(_PEM_END, "")
    if not body:
        return False, "CSR body is empty"
    if not all(ch.isalnum() or ch in "+/=" for ch in body):
        return False, "CSR is not valid base64/PEM"
    if len(body) < 12:
        return False, "CSR is too short"
    return True, "ok"


def _cert_signature(cert: dict[str, Any]) -> str:
    canonical = _canonical({key: cert[key] for key in _CERT_FIELDS})
    return hmac.new(_security_secret(), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def issue_certificate(
    evse_id: str,
    csr: str,
    certificate_type: str = "ChargingStationCertificate",
    ttl_s: int = _CERT_VALIDITY_S,
    now: float | None = None,
) -> dict[str, Any]:
    """Mint an HMAC-SHA256 signed station or ISO 15118 contract certificate."""
    ts = time.time() if now is None else float(now)
    serial_src = f"{evse_id}:{csr}:{int(ts)}:{certificate_type}".encode("utf-8")
    cert: dict[str, Any] = {
        "serial": hashlib.sha256(serial_src).hexdigest()[:24],
        "issuer": "CN=GridBalance-IoT CSMS",
        "subject": f"CN={evse_id}",
        "certificateType": certificate_type,
        "csrSha256": hashlib.sha256(csr.encode("utf-8")).hexdigest(),
        "notBefore": _iso(ts),
        "notAfter": _iso(ts + max(1, int(ttl_s))),
        "signatureAlgorithm": "HS256",
    }
    cert["signature"] = _cert_signature(cert)
    return cert


def verify_certificate(cert: Any, now: float | None = None) -> bool:
    """Verify integrity, signature and validity window of an issued certificate."""
    if not isinstance(cert, dict) or any(key not in cert for key in (*_CERT_FIELDS, "signature")):
        return False
    not_before = _parse_iso(cert.get("notBefore"))
    not_after = _parse_iso(cert.get("notAfter"))
    if not_before is None or not_after is None or not_after <= not_before:
        return False
    ts = time.time() if now is None else float(now)
    if ts < not_before or ts > not_after:
        return False
    try:
        expected = _cert_signature(cert)
    except (KeyError, TypeError, ValueError):
        return False
    return hmac.compare_digest(str(cert.get("signature", "")), expected)


def firmware_manifest_signature(version: str, sha256_hex: str, location: str) -> str:
    """HMAC-SHA256 signature over a firmware manifest (version|sha256|location)."""
    canonical = f"{version}|{sha256_hex.lower()}|{location}"
    return hmac.new(_security_secret(), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_firmware_signature(version: str, sha256_hex: str, location: str, signature: Any) -> bool:
    """Verify the signed firmware manifest before allowing a download/install."""
    if not isinstance(signature, str) or not signature:
        return False
    return hmac.compare_digest(signature.lower(), firmware_manifest_signature(version, sha256_hex, location))


def _frame_signing_input(unique_id: str, action: str, timestamp: int, nonce: str, payload: Any) -> bytes:
    payload_digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
    return f"{unique_id}|{action}|{timestamp}|{nonce}|{payload_digest}".encode("utf-8")


def sign_frame(
    unique_id: str,
    action: str,
    payload: dict[str, Any],
    timestamp: int | None = None,
    nonce: str | None = None,
) -> dict[str, Any]:
    """Produce the Security Profile 2 signature block attached as the 5th OCPP frame element."""
    ts = int(time.time() if timestamp is None else timestamp)
    use_nonce = nonce or secrets.token_hex(8)
    signing_input = _frame_signing_input(unique_id, action, ts, use_nonce, payload)
    signature = hmac.new(_security_secret(), signing_input, hashlib.sha256).hexdigest()
    return {"alg": "HS256", "timestamp": ts, "nonce": use_nonce, "signature": signature}


def verify_frame_signature(
    unique_id: str,
    action: str,
    payload: Any,
    security: Any,
    now: float | None = None,
    max_skew_s: float = FRAME_MAX_SKEW_S,
) -> tuple[bool, str]:
    """Validate a frame signature block. Returns ``(ok, error_description)``."""
    if not isinstance(security, dict):
        return False, "ProtocolError: missing security block"
    if security.get("alg") != "HS256":
        return False, "SecurityError: unsupported signature algorithm"
    raw_timestamp = security.get("timestamp")
    if raw_timestamp is None or isinstance(raw_timestamp, bool):
        return False, "SecurityError: missing frame timestamp"
    try:
        timestamp = float(raw_timestamp)
    except (TypeError, ValueError):
        return False, "SecurityError: missing frame timestamp"
    if not math.isfinite(timestamp):
        return False, "SecurityError: invalid frame timestamp"
    ts_now = time.time() if now is None else float(now)
    if abs(ts_now - timestamp) > max_skew_s:
        return False, "SecurityError: stale or future-dated frame"
    nonce = security.get("nonce")
    if not isinstance(nonce, str) or not (8 <= len(nonce) <= 64):
        return False, "SecurityError: invalid nonce"
    expected = hmac.new(
        _security_secret(),
        _frame_signing_input(unique_id, action, int(timestamp), nonce, payload),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(str(security.get("signature", "")), expected):
        return False, "SecurityError: invalid frame signature"
    return True, ""


class ReplayGuard:
    """Bounded TTL cache that rejects replayed OCPP uniqueIds and signature nonces."""

    def __init__(self, ttl_s: float = REPLAY_TTL_S, max_entries: int = REPLAY_MAX_PER_EVSE) -> None:
        self.ttl_s = float(ttl_s)
        self.max_entries = int(max_entries)
        self._lock = threading.Lock()
        self._seen: dict[str, dict[str, float]] = {}

    def accept(self, evse_id: str, token: str, now: float | None = None) -> bool:
        """Remember ``token`` for ``evse_id``; return False when it was already seen."""
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            entries = self._seen.setdefault(evse_id, {})
            for stale in [key for key, seen in entries.items() if ts - seen > self.ttl_s]:
                entries.pop(stale, None)
            if token in entries:
                return False
            if len(entries) >= self.max_entries:
                oldest = min(entries, key=entries.__getitem__)
                entries.pop(oldest, None)
            entries[token] = ts
            return True

    def clear(self, evse_id: str | None = None) -> None:
        with self._lock:
            if evse_id is None:
                self._seen.clear()
            else:
                self._seen.pop(evse_id, None)
