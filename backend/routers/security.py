"""Optional operator API key guard for mutating endpoints and WebSocket streams."""

from __future__ import annotations

import hmac
import os
from typing import Optional

from fastapi import Header, HTTPException, status


def verify_ws_token(token: Optional[str]) -> bool:
    """Verify ?token= for /ws when GRIDBALANCE_API_KEY is configured."""
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    if not expected:
        return True
    return bool(token and hmac.compare_digest(token, expected))


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    """Enforce constant-time X-API-Key header when GRIDBALANCE_API_KEY is configured."""
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header",
        )
