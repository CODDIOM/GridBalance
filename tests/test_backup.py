"""Backup tests: consistent SQLite copies, gzip and integrity verification."""

from __future__ import annotations

import gzip
import sqlite3

import pytest

from backend.backup import backup_database, sqlite_backup
from backend.control_core import ControlCoreState


def _live_db(path):
    core = ControlCoreState(str(path))
    core.run_control_cycle()
    core.db.upsert_site("site-backup", "Backup Test Site", 120.0, 2.0)
    return core


def test_sqlite_backup_is_consistent_and_verified(tmp_path) -> None:
    live = tmp_path / "live.db"
    core = _live_db(live)
    try:
        destination = tmp_path / "backups" / "gridbalance.db"
        result = backup_database(destination, db_path=live)

        assert result["engine"] == "sqlite"
        assert result["integrity"] == "ok"
        assert result["bytes"] > 0
        assert destination.exists()

        con = sqlite3.connect(destination)
        try:
            assert con.execute("SELECT COUNT(*) FROM telemetry_logs").fetchone()[0] >= 1
            assert con.execute("SELECT COUNT(*) FROM sites WHERE site_id = 'site-backup'").fetchone()[0] == 1
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            con.close()
    finally:
        core.db.close()


def test_sqlite_backup_gzip(tmp_path) -> None:
    live = tmp_path / "live.db"
    core = _live_db(live)
    try:
        destination = tmp_path / "gridbalance.db.gz"
        result = backup_database(destination, db_path=live, compress=True)

        assert result["compressed"] is True
        assert destination.read_bytes()[:2] == b"\x1f\x8b"
        assert not (tmp_path / "gridbalance.db.gz.tmp").exists()
        with gzip.open(destination, "rb") as fh:
            assert fh.read(16) == b"SQLite format 3\x00"
    finally:
        core.db.close()


def test_backup_missing_source_fails_loudly(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        sqlite_backup(tmp_path / "nope.db", tmp_path / "out.db")
