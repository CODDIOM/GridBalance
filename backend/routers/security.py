"""Optional operator API key guard for mutating endpoints."""

from __future__ import annotations

import os
from typing import Optional

from fastapi import Header, HTTPException, status


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    """Enforce X-API-Key header when GRIDBALANCE_API_KEY is configured."""
    expected = os.getenv("GRIDBALANCE_API_KEY", "").strip()
    if expected and x_api_key != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header",
        )
