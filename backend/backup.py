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
from pathlib import Path
from typing import Any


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
