"""Runtime environment detection and production configuration validation.

Local development and the static demo intentionally run without credentials. Production
deployments must opt in with ``GRIDBALANCE_ENV=production`` (or ``prod``); in that mode the
control core refuses to start unless authentication, token signing and CORS are configured
explicitly, so a misconfigured container can never expose an unauthenticated admin API.
"""

from __future__ import annotations

import os

PRODUCTION_ENVS = {"production", "prod"}

API_KEY_ENVS = (
    "GRIDBALANCE_ADMIN_KEY",
    "GRIDBALANCE_API_KEY",
    "GRIDBALANCE_VIEWER_KEY",
)


def environment() -> str:
    """Return the normalized deployment environment (default: development)."""
    return os.getenv("GRIDBALANCE_ENV", "development").strip().lower() or "development"


def is_production() -> bool:
    """True when the process is expected to serve real traffic."""
    return environment() in PRODUCTION_ENVS


def configured_api_keys() -> dict[str, str]:
    """Configured RBAC keys, omitting empty values."""
    return {name: value.strip() for name in API_KEY_ENVS if (value := os.getenv(name, "")).strip()}


def cors_origins() -> list[str]:
    """Explicit CORS origins from the environment (``*`` only when unset)."""
    raw = os.getenv("GRIDBALANCE_CORS_ORIGINS", "").strip()
    if not raw:
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()] or ["*"]


def validate_runtime_config() -> list[str]:
    """Return a list of blocking production configuration problems.

    Development (the default) always validates cleanly, so local demos and the test suite
    keep working without credentials.
    """
    if not is_production():
        return []

    problems: list[str] = []
    if not configured_api_keys():
        problems.append(
            "No RBAC key configured: set GRIDBALANCE_ADMIN_KEY (and optionally "
            "GRIDBALANCE_API_KEY / GRIDBALANCE_VIEWER_KEY)."
        )
    if not os.getenv("GRIDBALANCE_JWT_SECRET", "").strip():
        problems.append("GRIDBALANCE_JWT_SECRET is required to sign bearer tokens in production.")
    origins = cors_origins()
    if "*" in origins:
        problems.append(
            "GRIDBALANCE_CORS_ORIGINS must list explicit origins in production (wildcard is not allowed)."
        )
    return problems


def enforce_runtime_config() -> None:
    """Fail fast at startup when a production deployment is not safely configured."""
    problems = validate_runtime_config()
    if problems:
        raise RuntimeError(
            "Refusing to start GridBalance-IoT in production mode:\n- " + "\n- ".join(problems)
        )
