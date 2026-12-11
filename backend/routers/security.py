"""RBAC guards for mutating/read endpoints, WebSocket streams and write rate limiting."""

from __future__ import annotations

import os
import re
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import Header, HTTPException, Request, status

from backend.auth import resolve_role_for_key, verify_auth_token
from backend.settings import is_production

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    """Clear in-memory sliding-window request buckets (for tests)."""
    _RATE_BUCKETS.clear()


def _rate_limit_via_database(request: Request, client_key: str, limit_rpm: int) -> tuple[bool, int] | None:
    """Use the shared database counter when available so every worker shares one quota."""
    core = getattr(request.app.state, "core", None)
    db = getattr(core, "db", None)
    if db is None or not hasattr(db, "hit_rate_limit"):
        return None
    try:
        return db.hit_rate_limit(client_key, limit_rpm)
    except Exception:  # noqa: BLE001 - fall back to the in-process window
        return None


def enforce_rate_limit(request: Request) -> None:
    """Apply fixed-window write rate limiting when GRIDBALANCE_RATE_LIMIT_RPM > 0."""
    limit_rpm = int(os.getenv("GRIDBALANCE_RATE_LIMIT_RPM", "300"))
    if limit_rpm <= 0:
        return
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client_ip = forwarded or (request.client.host if request.client else "unknown")
    shared = _rate_limit_via_database(request, client_ip, limit_rpm)
    if shared is not None:
        allowed, retry_after = shared
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({limit_rpm} req/min)",
                headers={"Retry-After": str(retry_after)},
            )
        return
    now = time.monotonic()
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and (now - bucket[0]) >= 60.0:
        bucket.popleft()
    if len(bucket) >= limit_rpm:
        retry_after = max(1, int(60.0 - (now - bucket[0])))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded ({limit_rpm} req/min)",
            headers={"Retry-After": str(retry_after)},
        )
    bucket.append(now)


def _sanitize_operator(raw: Optional[str]) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.\-@]", "", (raw or "").strip())
    return cleaned[:48] if cleaned else "local-operator"


def verify_ws_token(token: Optional[str]) -> bool:
    """Verify ?token= for /ws against configured API keys or signed bearer token."""
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    admin_key = os.getenv("GRIDBALANCE_ADMIN_KEY", "").strip()
    viewer_key = os.getenv("GRIDBALANCE_VIEWER_KEY", "").strip()
    if not (expected or admin_key or viewer_key):
        # Refuse unauthenticated WebSocket streams in production; keep local demo open.
        return not is_production()
    if not token:
        return False
    if verify_auth_token(token) is not None:
        return True
    return resolve_role_for_key(token) is not None


def get_operator(request: Request) -> str:
    """Return the authenticated or declared operator identifier for audit logs."""
    return getattr(request.state, "operator", "local-operator")


def _extract_identity(
    authorization: Optional[str],
    x_api_key: Optional[str],
    x_operator: Optional[str],
) -> tuple[str, str]:
    keys_configured = any(
        os.getenv(k, "").strip() for k in ("GRIDBALANCE_API_KEY", "GRIDBALANCE_ADMIN_KEY", "GRIDBALANCE_VIEWER_KEY")
    )
    if authorization and authorization.lower().startswith("bearer "):
        claims = verify_auth_token(authorization[7:].strip())
        if claims:
            return _sanitize_operator(claims.get("sub")), str(claims["role"])
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Bearer token")

    if keys_configured:
        if not x_api_key:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing X-API-Key header")
        role = resolve_role_for_key(x_api_key)
        if role is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing X-API-Key header")
        return _sanitize_operator(x_operator or f"{role}-key"), role

    if is_production():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required but no RBAC keys are configured",
        )
    return _sanitize_operator(x_operator or "local-operator"), "admin"


def authenticate_read_request(request: Request) -> None:
    """Require authentication for read endpoints in production (all roles allowed).

    Development and the static demo remain unauthenticated so the local dashboard works
    without credentials. The HTTP middleware in ``backend.main`` calls this for every
    ``/api/*`` path except the health and login probes.
    """
    if not is_production():
        return
    operator, role = _extract_identity(
        request.headers.get("authorization"),
        request.headers.get("x-api-key"),
        request.headers.get("x-operator"),
    )
    request.state.operator = operator
    request.state.role = role


def require_api_key(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
    x_operator: Optional[str] = Header(default=None),
) -> str:
    """Enforce RBAC (operator/admin) via Bearer token or X-API-Key plus rate limiting."""
    enforce_rate_limit(request)
    operator, role = _extract_identity(authorization, x_api_key, x_operator)
    if role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewer role is read-only")
    request.state.operator = operator
    request.state.role = role
    return operator


def require_admin(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
    x_operator: Optional[str] = Header(default=None),
) -> str:
    """Enforce admin RBAC role on privileged administrative routes."""
    operator = require_api_key(request, authorization, x_api_key, x_operator)
    if getattr(request.state, "role", "operator") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return operator
