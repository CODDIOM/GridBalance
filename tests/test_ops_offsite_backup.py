"""Production ops: offsite (S3-compatible) backup upload and endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from backend.backup import upload_backup
from backend.control_core import ControlCoreState
from backend.main import app
from backend.routers.security import reset_rate_limiter


def test_upload_backup_uses_injected_client(tmp_path) -> None:
    src = tmp_path / "archive.db.gz"
    src.write_bytes(b"SQLite format 3\x00" + b"x" * 16)

    client = MagicMock()
    result = upload_backup(src, bucket="gridbalance-backups", client=client)

    assert result["status"] == "uploaded"
    assert result["bucket"] == "gridbalance-backups"
    assert result["bytes"] == src.stat().st_size
    client.upload_fileobj.assert_called_once()


def test_offsite_backup_endpoint_requires_bucket(tmp_path, monkeypatch) -> None:
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv("GRIDBALANCE_BACKUP_S3_BUCKET", raising=False)
    (tmp_path / "backups").mkdir()
    core = ControlCoreState(str(tmp_path / "live.db"))
    core.run_control_cycle()
    prev_core = app.state.core
    app.state.core = core
    try:
        client = TestClient(app)
        resp = client.post("/api/system/backup/offsite")
        assert resp.status_code == 400
        assert "GRIDBALANCE_BACKUP_S3_BUCKET" in resp.json()["detail"]
    finally:
        core.db.close()
        app.state.core = prev_core


def test_offsite_backup_endpoint_uploads(tmp_path, monkeypatch) -> None:
    reset_rate_limiter()
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    monkeypatch.setenv("GRIDBALANCE_BACKUP_DIR", str(backup_dir))
    monkeypatch.setenv("GRIDBALANCE_BACKUP_S3_BUCKET", "gridbalance-backups")
    monkeypatch.setenv("GRIDBALANCE_BACKUP_S3_ACCESS_KEY_ID", "AKIA")
    monkeypatch.setenv("GRIDBALANCE_BACKUP_S3_SECRET_ACCESS_KEY", "secret")

    core = ControlCoreState(str(tmp_path / "live.db"))
    core.run_control_cycle()
    prev_core = app.state.core
    app.state.core = core
    try:
        # Patch boto3 client factory to avoid network.
        import backend.backup as backup_mod

        mock_client = MagicMock()
        monkeypatch.setattr(backup_mod, "_s3_client", lambda: mock_client)

        client = TestClient(app)
        resp = client.post("/api/system/backup/offsite")
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert payload["status"] == "created+uploaded"
        assert payload["offsite"]["bucket"] == "gridbalance-backups"
        mock_client.upload_fileobj.assert_called_once()
    finally:
        core.db.close()
        app.state.core = prev_core
