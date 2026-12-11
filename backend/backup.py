"""Database backup helpers for operations.

SQLite uses the online backup API, so a live control-core process can be backed up without
stopping the 2 s loop; the copy is then integrity-checked. PostgreSQL delegates to
``pg_dump`` (custom format, restorable with ``pg_restore``). Optional gzip compression is
applied after the consistent copy is produced.
"""

from __future__ import annotations

import gzip
import os
import shutil
import sqlite3
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKUP_PREFIX = "gridbalance-"


def _gzip_in_place(source: Path, destination: Path) -> None:
    with source.open("rb") as raw, gzip.open(destination, "wb") as compressed:
        shutil.copyfileobj(raw, compressed)
    source.unlink()


def sqlite_backup(source: Path, destination: Path, compress: bool = False) -> dict[str, Any]:
    """Create a consistent SQLite copy and verify its integrity."""
    if not source.exists():
        raise FileNotFoundError(f"SQLite database not found: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    target = destination
    if compress:
        target = destination.with_suffix(destination.suffix + ".tmp")
    if target.exists():
        target.unlink()
    # Open read-only so a live WAL database is copied consistently without locking writers.
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        integrity = str(dst.execute("PRAGMA integrity_check").fetchone()[0])
        if integrity != "ok":
            raise RuntimeError(f"SQLite backup integrity check failed: {integrity}")
    finally:
        dst.close()
        src.close()
    if compress:
        _gzip_in_place(target, destination)
    return {
        "engine": "sqlite",
        "source": str(source),
        "destination": str(destination),
        "bytes": destination.stat().st_size,
        "compressed": compress,
        "integrity": integrity,
    }


def postgres_backup(database_url: str, destination: Path) -> dict[str, Any]:
    """Run ``pg_dump`` into a custom-format archive."""
    pg_dump = shutil.which("pg_dump")
    if pg_dump is None:
        raise RuntimeError(
            "pg_dump is not installed; install the PostgreSQL client tools to back up DATABASE_URL."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            pg_dump,
            f"--dbname={database_url}",
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            f"--file={destination}",
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"pg_dump failed ({proc.returncode}): {proc.stderr.strip()}")
    return {
        "engine": "postgresql",
        "destination": str(destination),
        "bytes": destination.stat().st_size,
        "compressed": False,
        "integrity": "pg_dump",
    }


def backup_database(
    output: str | Path,
    *,
    db_path: str | Path | None = None,
    database_url: str | None = None,
    compress: bool = False,
) -> dict[str, Any]:
    """Back up the configured database (``DATABASE_URL`` wins over the SQLite path)."""
    destination = Path(output)
    url = (database_url or os.getenv("DATABASE_URL") or "").strip()
    if url.startswith("postgresql"):
        if compress:
            with tempfile.TemporaryDirectory() as tmp:
                archive = Path(tmp) / "database.dump"
                result = postgres_backup(url, archive)
                destination.parent.mkdir(parents=True, exist_ok=True)
                _gzip_in_place(archive, destination)
                result.update(destination=str(destination), bytes=destination.stat().st_size, compressed=True)
                return result
        return postgres_backup(url, destination)
    source = Path(db_path or os.getenv("GRIDBALANCE_DB_PATH") or "gridbalance.db")
    return sqlite_backup(source, destination, compress=compress)


def rotate_backups(directory: str | Path, keep: int, prefix: str = BACKUP_PREFIX) -> list[str]:
    """Delete the oldest backups beyond ``keep``; returns the removed paths.

    Newest files are kept by modification time, so a manually copied archive in the same
    directory is only pruned when it matches the generated ``gridbalance-*`` prefix.
    """
    if keep <= 0:
        return []
    folder = Path(directory)
    if not folder.is_dir():
        return []
    files = sorted(
        (p for p in folder.iterdir() if p.is_file() and p.name.startswith(prefix)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed: list[str] = []
    for stale in files[keep:]:
        stale.unlink(missing_ok=True)
        removed.append(str(stale))
    return removed


def scheduled_backup(
    directory: str | Path,
    *,
    db_path: str | Path | None = None,
    database_url: str | None = None,
    compress: bool = True,
    keep: int = 7,
) -> dict[str, Any]:
    """Write one timestamped, verified backup into ``directory`` and apply rotation."""
    url = (database_url if database_url is not None else os.getenv("DATABASE_URL") or "").strip()
    suffix = ".dump" if url.startswith("postgresql") else ".db"
    if compress:
        suffix += ".gz"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = Path(directory) / f"{BACKUP_PREFIX}{stamp}{suffix}"
    result = backup_database(
        destination, db_path=db_path, database_url=url or None, compress=compress
    )
    result["removed"] = rotate_backups(directory, keep)
    return result
