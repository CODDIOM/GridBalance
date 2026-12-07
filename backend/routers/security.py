"""Optional operator API key guard for mutating endpoints and WebSocket streams."""

from __future__ import annotations

import hmac
import os
import re
from typing import Optional

from fastapi import Header, HTTPException, Request, status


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
    """Enforce constant-time X-API-Key header when GRIDBALANCE_API_KEY is configured."""
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header",
        )
    operator = _sanitize_operator(x_operator or ("api-key-operator" if expected else "local-operator"))
    request.state.operator = operator
    return operator
