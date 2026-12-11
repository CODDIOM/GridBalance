"""Production hardening: fail-closed auth, startup validation, readiness and versions."""

from __future__ import annotations

import json
import logging
import sys
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import settings
from backend.auth import resolve_role_for_key
from backend.control_core import ControlCoreState
from backend.database import TelemetryDatabase
from backend.logging_config import JsonFormatter, json_logs_enabled
from backend.main import app
from backend.routers.security import _extract_identity, reset_rate_limiter, verify_ws_token
from shared.config import APP_VERSION

ROOT = Path(__file__).resolve().parent.parent


def _clear_auth_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in settings.API_KEY_ENVS + ("GRIDBALANCE_JWT_SECRET", "GRIDBALANCE_CORS_ORIGINS"):
        monkeypatch.delenv(key, raising=False)


def test_production_config_rejects_open_auth_and_wildcard(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    _clear_auth_env(monkeypatch)

    problems = settings.validate_runtime_config()
    assert len(problems) == 3
    assert any("RBAC key" in p for p in problems)
    assert any("JWT_SECRET" in p for p in problems)
    assert any("CORS" in p for p in problems)
    with pytest.raises(RuntimeError):
        settings.enforce_runtime_config()


def test_production_config_accepts_hardened_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    monkeypatch.setenv("GRIDBALANCE_ADMIN_KEY", "adm-secret")
    monkeypatch.setenv("GRIDBALANCE_JWT_SECRET", "jwt-secret")
    monkeypatch.setenv("GRIDBALANCE_CORS_ORIGINS", "https://ops.example.com")

    assert settings.validate_runtime_config() == []
    settings.enforce_runtime_config()
    assert resolve_role_for_key("adm-secret") == "admin"


def test_production_authentication_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    _clear_auth_env(monkeypatch)

    assert resolve_role_for_key("anything") is None
    assert verify_ws_token(None) is False
    with pytest.raises(HTTPException) as exc:
        _extract_identity(None, None, "attacker")
    assert exc.value.status_code == 401

    # Local development keeps the zero-config demo flow.
    monkeypatch.setenv("GRIDBALANCE_ENV", "development")
    assert resolve_role_for_key("anything") == "admin"
    assert verify_ws_token(None) is True
    assert _extract_identity(None, None, "local") == ("local", "admin")


def test_readiness_probe_reports_database_and_rejects_when_down(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_ENV", "development")
    prev_core = app.state.core
    core = ControlCoreState(":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        health = client.get("/api/health").json()
        assert health["version"] == APP_VERSION
        assert health["environment"] == "development"
        assert health["database_ok"] is True

        ready = client.get("/api/health/ready")
        assert ready.status_code == 200
        body = ready.json()
        assert body["version"] == APP_VERSION
        assert body["checks"]["database"] is True
        assert body["checks"]["control_loop"] is True

        # A stale control loop must fail readiness even when the DB answers.
        core.run_control_cycle()
        core.last_cycle_monotonic = time.monotonic() - 60.0
        stale = client.get("/api/health/ready")
        assert stale.status_code == 503
        assert stale.json()["checks"]["control_loop"] is False

        monkeypatch.setattr(core.db, "ping", lambda: False)
        down = client.get("/api/health/ready")
        assert down.status_code == 503
        assert down.json()["status"] == "unhealthy"
        assert down.json()["checks"]["database"] is False
    finally:
        app.state.core = prev_core


def test_production_reads_require_authentication(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    monkeypatch.setenv("GRIDBALANCE_ADMIN_KEY", "adm-read")
    monkeypatch.setenv("GRIDBALANCE_VIEWER_KEY", "view-read")
    monkeypatch.setenv("GRIDBALANCE_JWT_SECRET", "jwt-secret")
    monkeypatch.setenv("GRIDBALANCE_CORS_ORIGINS", "https://ops.example.com")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/summary").status_code == 401
        assert client.get("/api/summary", headers={"X-API-Key": "adm-read"}).status_code == 200
        assert client.get("/api/summary", headers={"X-API-Key": "view-read"}).status_code == 200
        viewer_write = client.post(
            "/api/tariff/spot", json={"spot_price_tl": 3.4}, headers={"X-API-Key": "view-read"}
        )
        assert viewer_write.status_code == 403
    finally:
        app.state.core = prev_core
        reset_rate_limiter()


def test_rate_limit_window_is_shared_across_workers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_RATE_LIMIT_RPM", "2")
    prev_core = app.state.core
    db_path = tmp_path / "shared-rate-limit.db"
    first = ControlCoreState(str(db_path))
    app.state.core = first
    try:
        client = TestClient(app)
        for price in (3.1, 3.2):
            assert client.post("/api/tariff/spot", json={"spot_price_tl": price}).status_code == 200
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.3}).status_code == 429

        # A second process/worker opening the same database must see the same window.
        second = ControlCoreState(str(db_path))
        app.state.core = second
        blocked = client.post("/api/tariff/spot", json={"spot_price_tl": 3.4})
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
    finally:
        app.state.core = prev_core
        reset_rate_limiter()


def test_retention_prunes_only_expired_completed_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_RETENTION_TELEMETRY_DAYS", "7")
    assert settings.retention_days()["telemetry_days"] == 7

    core = ControlCoreState(":memory:")
    core.run_control_cycle()
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=30)).isoformat()
    fresh = (now - timedelta(days=1)).isoformat()

    core.db._conn.execute("UPDATE telemetry_logs SET timestamp = ?", (old,))
    core.db._conn.commit()
    core.db.upsert_session(
        {
            "session_id": "old-complete",
            "evse_id": "evse-1",
            "started_at": old,
            "ended_at": old,
            "energy_kwh": 12.0,
            "peak_current_a": 16.0,
            "throttle_events": 0,
            "status": "completed",
        }
    )
    core.db.upsert_session(
        {
            "session_id": "fresh-complete",
            "evse_id": "evse-2",
            "started_at": fresh,
            "ended_at": fresh,
            "energy_kwh": 4.0,
            "peak_current_a": 10.0,
            "throttle_events": 0,
            "status": "completed",
        }
    )
    core.db.upsert_session(
        {
            "session_id": "old-active",
            "evse_id": "evse-3",
            "started_at": old,
            "ended_at": None,
            "energy_kwh": 1.0,
            "peak_current_a": 9.0,
            "throttle_events": 0,
            "status": "charging",
        }
    )
    base_outcome = {
        "action_kind": "set_fleet_cap",
        "severity": "warning",
        "confidence": 0.8,
        "headroom_before_a": 1.0,
        "headroom_after_a": 3.0,
        "managed_total_before_a": 99.0,
        "managed_total_after_a": 97.0,
        "success": True,
    }
    core.db.log_agent_outcome({**base_outcome, "insight_id": "R4-congestion", "timestamp": old})
    core.db.log_agent_outcome({**base_outcome, "insight_id": "R4-congestion", "timestamp": fresh})

    deleted = core.db.prune_retention(telemetry_days=7, session_days=7, agent_days=7)
    assert deleted == {"telemetry_logs": 1, "charging_sessions": 1, "agent_outcomes": 1}
    assert core.db.recent_telemetry(limit=10) == []
    assert {s["session_id"] for s in core.db.list_sessions(limit=10)} == {"fresh-complete", "old-active"}
    assert core.db.agent_outcome_stats()["R4-congestion"]["samples"] == 1

    # Disabled windows (0) are a no-op rather than deleting everything.
    assert core.db.prune_retention(telemetry_days=0, session_days=0, agent_days=0) == {
        "telemetry_logs": 0,
        "charging_sessions": 0,
        "agent_outcomes": 0,
    }


def test_production_refuses_silent_sqlite_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    fake = types.ModuleType("psycopg")

    def _boom(*args: object, **kwargs: object) -> None:
        raise OSError("database unreachable")

    fake.connect = _boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "psycopg", fake)
    with pytest.raises(RuntimeError, match="refusing to fall back"):
        TelemetryDatabase(database_url="postgresql://user:pass@db:5432/gridbalance")

    # Development keeps the zero-config SQLite fallback.
    monkeypatch.setenv("GRIDBALANCE_ENV", "development")
    db = TelemetryDatabase(
        db_path=":memory:", database_url="postgresql://user:pass@db:5432/gridbalance"
    )
    assert db.ping() is True
    db.close()


def test_docs_are_opt_in_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_ENV", "development")
    assert settings.docs_enabled() is True
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    monkeypatch.delenv("GRIDBALANCE_ENABLE_DOCS", raising=False)
    assert settings.docs_enabled() is False
    monkeypatch.setenv("GRIDBALANCE_ENABLE_DOCS", "1")
    assert settings.docs_enabled() is True


def test_request_ids_are_echoed_and_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_ENV", "development")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        generated = client.get("/api/health")
        assert generated.headers["X-Request-ID"]

        echoed = client.get("/api/health", headers={"X-Request-ID": "trace-abc.123"})
        assert echoed.headers["X-Request-ID"] == "trace-abc.123"

        sanitized = client.get("/api/health", headers={"X-Request-ID": "bad id<script>"})
        assert sanitized.headers["X-Request-ID"] == "badidscript"
    finally:
        app.state.core = prev_core


def test_json_log_formatter_emits_structured_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRIDBALANCE_LOG_JSON", "1")
    assert json_logs_enabled() is True
    record = logging.LogRecord(
        name="gridbalance.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request",
        args=(),
        exc_info=None,
    )
    record.request_id = "abc123"
    record.method = "GET"
    record.path = "/api/health"
    record.status = 200
    record.duration_ms = 1.25
    payload = json.loads(JsonFormatter().format(record))
    assert payload["level"] == "INFO"
    assert payload["message"] == "request"
    assert payload["request_id"] == "abc123"
    assert payload["status"] == 200
    assert "ts" in payload


def test_openapi_and_catalog_use_the_same_version() -> None:
    reset_rate_limiter()
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        assert app.version == APP_VERSION
        assert client.get("/openapi.json").json()["info"]["version"] == APP_VERSION
        catalog = client.get("/api/system/endpoints").json()
        assert catalog["version"] == APP_VERSION
        assert "/api/health/ready" in catalog["endpoints"]
    finally:
        app.state.core = prev_core


def test_container_runs_unprivileged_with_healthcheck() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "USER gridbalance" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "uvicorn" in dockerfile
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GRIDBALANCE_JWT_SECRET" in env_example
    assert ".env" in (ROOT / ".gitignore").read_text(encoding="utf-8")
