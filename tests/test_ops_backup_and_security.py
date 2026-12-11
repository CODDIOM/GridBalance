"""Production ops: rotating backups, on-demand backup API, security headers and metrics auth."""

from __future__ import annotations

import gzip
import json
import os

from fastapi.testclient import TestClient

from backend.backup import BACKUP_PREFIX, rotate_backups, scheduled_backup
from backend.control_core import ControlCoreState
from backend.main import app
from backend.routers.security import reset_rate_limiter


def _live_core(tmp_path):
    core = ControlCoreState(str(tmp_path / "live.db"))
    core.run_control_cycle()
    return core


def test_rotate_backups_keeps_newest_and_ignores_foreign_files(tmp_path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()
    made = []
    for i in range(4):
        path = folder / f"{BACKUP_PREFIX}2026010{i}T000000Z.db"
        path.write_bytes(b"x")
        os.utime(path, (1_000 + i, 1_000 + i))
        made.append(path)
    foreign = folder / "manual-copy.db"
    foreign.write_bytes(b"y")

    assert rotate_backups(folder, keep=2) == [str(made[1]), str(made[0])]
    assert sorted(p.name for p in folder.iterdir()) == sorted(
        [made[3].name, made[2].name, foreign.name]
    )

    assert rotate_backups(folder, keep=0) == []
    assert rotate_backups(tmp_path / "missing", keep=1) == []


def test_scheduled_backup_is_timestamped_verified_and_compressed(tmp_path) -> None:
    core = _live_core(tmp_path)
    try:
        folder = tmp_path / "backups"
        result = scheduled_backup(folder, db_path=core.db.db_path, compress=True, keep=7)

        destination = tmp_path / "backups" / os.path.basename(result["destination"])
        assert destination.exists()
        assert destination.name.startswith(BACKUP_PREFIX)
        assert destination.name.endswith(".db.gz")
        assert result["integrity"] == "ok"
        assert result["compressed"] is True
        assert result["removed"] == []
        with gzip.open(destination, "rb") as fh:
            assert fh.read(16) == b"SQLite format 3\x00"
    finally:
        core.db.close()


def test_on_demand_backup_endpoint_writes_into_configured_directory(tmp_path, monkeypatch) -> None:
    reset_rate_limiter()
    monkeypatch.setitem(os.environ, "GRIDBALANCE_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setitem(os.environ, "GRIDBALANCE_BACKUP_KEEP", "5")
    prev_core = app.state.core
    core = _live_core(tmp_path)
    app.state.core = core
    try:
        client = TestClient(app)
        response = client.post("/api/system/backup")
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["status"] == "created"
        assert payload["integrity"] == "ok"
        assert payload["bytes"] > 0
        assert os.path.exists(payload["destination"])
        assert payload["destination"].startswith(str(tmp_path / "backups"))

        listing = client.get("/api/system/backups").json()
        assert listing["configured"] is True
        assert listing["keep"] == 5
        assert [b["name"] for b in listing["backups"]] == [os.path.basename(payload["destination"])]
        assert any("backup" in a.message.lower() for a in core.alerts)
    finally:
        core.db.close()
        app.state.core = prev_core


def test_backup_endpoint_requires_configured_directory(monkeypatch) -> None:
    reset_rate_limiter()
    monkeypatch.delenv("GRIDBALANCE_BACKUP_DIR", raising=False)
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        response = client.post("/api/system/backup")
        assert response.status_code == 400
        assert "GRIDBALANCE_BACKUP_DIR" in response.json()["detail"]
        assert client.get("/api/system/backups").json() == {
            "configured": False,
            "directory": None,
            "backups": [],
        }
    finally:
        app.state.core = prev_core


def test_security_headers_are_applied_to_every_response() -> None:
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert "geolocation=()" in response.headers["Permissions-Policy"]
        assert "Strict-Transport-Security" not in response.headers
    finally:
        app.state.core = prev_core


def test_metrics_requires_authentication_in_production(monkeypatch) -> None:
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_ENV", "production")
    monkeypatch.setenv("GRIDBALANCE_ADMIN_KEY", "adm-secret")
    monkeypatch.setenv("GRIDBALANCE_JWT_SECRET", "jwt-secret")
    monkeypatch.setenv("GRIDBALANCE_CORS_ORIGINS", "https://ops.example.com")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        anonymous = client.get("/metrics")
        assert anonymous.status_code == 401
        assert anonymous.headers["X-Content-Type-Options"] == "nosniff"

        authorized = client.get("/metrics", headers={"X-API-Key": "adm-secret"})
        assert authorized.status_code == 200
        assert "gridbalance" in authorized.text.lower() or "feeder" in authorized.text.lower()
        assert authorized.headers["Strict-Transport-Security"].startswith("max-age=")
        assert json.loads(client.get("/api/health").text)["status"] == "ok"
    finally:
        app.state.core = prev_core
