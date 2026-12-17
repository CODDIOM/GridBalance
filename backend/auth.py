"""Stateless HMAC-SHA256 bearer token issuance and RBAC role resolution."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Literal

from backend.settings import is_production

Role = Literal["viewer", "operator", "admin"]
_PROCESS_SECRET = secrets.token_hex(32)


def _signing_secret() -> bytes:
    raw = os.getenv("GRIDBALANCE_JWT_SECRET") or os.getenv("GRIDBALANCE_API_KEY") or _PROCESS_SECRET
    return raw.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    pad = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode((raw + pad).encode("ascii"))


def issue_auth_token(username: str, role: Role = "operator", ttl_seconds: int = 3600) -> str:
    """Issue a signed JWT-compatible HS256 bearer token."""
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {"sub": username, "role": role, "exp": int(time.time()) + ttl_seconds},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(_signing_secret(), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def verify_auth_token(token: str) -> dict | None:
    """Verify HS256 bearer token signature and expiration."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(hmac.new(_signing_secret(), signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(sig_b64, expected_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None
        if payload.get("role") not in ("viewer", "operator", "admin"):
            return None
        return payload
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return None


def resolve_role_for_key(secret_key: str) -> Role | None:
    """Resolve RBAC role from configured GRIDBALANCE_*_KEY env vars."""
    admin_key = os.getenv("GRIDBALANCE_ADMIN_KEY", "").strip()
    op_key = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    viewer_key = os.getenv("GRIDBALANCE_VIEWER_KEY", "").strip()

    if not (admin_key or op_key or viewer_key):
        # Fail closed in production; local development and the static demo stay open.
        return None if is_production() else "admin"
    if admin_key and hmac.compare_digest(secret_key, admin_key):
        return "admin"
    if op_key and hmac.compare_digest(secret_key, op_key):
        # Preserve backward compatibility: single GRIDBALANCE_API_KEY has full admin rights unless ADMIN_KEY is set
        return "operator" if admin_key else "admin"
    if viewer_key and hmac.compare_digest(secret_key, viewer_key):
        return "viewer"
    return None
