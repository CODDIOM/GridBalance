"""Optional operator API key guard for mutating endpoints and WebSocket streams."""

from __future__ import annotations

import hmac
import os
import re
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import Header, HTTPException, Request, status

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
    """Verify ?token= for /ws when GRIDBALANCE_API_KEY is configured."""
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    if not expected:
        return True
    return bool(token and hmac.compare_digest(token, expected))


def get_operator(request: Request) -> str:
    """Return the authenticated or declared operator identifier for audit logs."""
    return getattr(request.state, "operator", "local-operator")


def require_api_key(
    request: Request,
    x_api_key: Optional[str] = Header(default=None),
    x_operator: Optional[str] = Header(default=None),
) -> str:
    """Enforce constant-time X-API-Key header and rate limit on mutating routes."""
    enforce_rate_limit(request)
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header",
        )
    operator = _sanitize_operator(x_operator or ("api-key-operator" if expected else "local-operator"))
    request.state.operator = operator
    return operator
