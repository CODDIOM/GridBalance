"""Optional operator API key guard for mutating endpoints and WebSocket streams."""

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


def enforce_rate_limit(request: Request) -> None:
    """Apply sliding-window write rate limiting when GRIDBALANCE_RATE_LIMIT_RPM > 0."""
    limit_rpm = int(os.getenv("GRIDBALANCE_RATE_LIMIT_RPM", "300"))
    if limit_rpm <= 0:
        return
    client_ip = request.client.host if request.client else "unknown"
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
