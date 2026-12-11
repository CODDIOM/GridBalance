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


def docs_enabled() -> bool:
    """Interactive API docs are on in development, opt-in only in production."""
    if not is_production():
        return True
    return os.getenv("GRIDBALANCE_ENABLE_DOCS", "0").strip().lower() in {"1", "true", "yes"}


def configured_worker_count() -> int:
    """Best-effort worker count for the duplicate-controller warning."""
    for name in ("WEB_CONCURRENCY", "UVICORN_WORKERS", "GUNICORN_WORKERS"):
        raw = os.getenv(name, "").strip()
        if raw.isdigit():
            return int(raw)
    return 1


def _days_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def retention_days() -> dict[str, int]:
    """History retention windows in days; ``0`` disables pruning for that table."""
    return {
        "telemetry_days": _days_env("GRIDBALANCE_RETENTION_TELEMETRY_DAYS", 7),
        "session_days": _days_env("GRIDBALANCE_RETENTION_SESSION_DAYS", 365),
        "agent_days": _days_env("GRIDBALANCE_RETENTION_AGENT_DAYS", 90),
    }


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def backup_directory() -> str:
    """Directory for automatic backups; empty disables the background task."""
    return os.getenv("GRIDBALANCE_BACKUP_DIR", "").strip()


def backup_interval_hours() -> float:
    """Hours between automatic backups (``0`` disables scheduling)."""
    raw = os.getenv("GRIDBALANCE_BACKUP_INTERVAL_HOURS", "24").strip()
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 24.0


def backup_keep() -> int:
    """How many timestamped backups to retain (``0`` keeps everything)."""
    raw = os.getenv("GRIDBALANCE_BACKUP_KEEP", "7").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 7


def backup_compressed() -> bool:
    """Gzip automatic backups; enabled by default to save volume space."""
    return _bool_env("GRIDBALANCE_BACKUP_GZIP", True)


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
