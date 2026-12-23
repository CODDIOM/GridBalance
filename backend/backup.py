"""Database backup helpers for operations.

SQLite uses the online backup API, so a live control-core process can be backed up without
stopping the 2 s loop; the copy is then integrity-checked. PostgreSQL delegates to
``pg_dump`` (custom format, restorable with ``pg_restore``). Optional gzip compression is
applied after the consistent copy is produced.
"""

from __future__ import annotations

try:  # optional dependency for offsite S3-compatible uploads
    import boto3
except Exception:  # pragma: no cover - boto3 is declared in pyproject
    boto3 = None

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
    try:
        digest = backup_checksum(destination)
        result["checksum"] = digest
        result["sha256"] = digest
    except Exception:  # noqa: BLE001
        pass
    return result


def _s3_client():
    """Build an S3-compatible client from the current settings (lazy import)."""
    if boto3 is None:
        raise RuntimeError(
            "boto3 is not installed; install it to enable offsite backups."
        )

    from backend import settings

    kwargs: dict[str, Any] = {"region_name": settings.backup_s3_region()}
    endpoint = settings.backup_s3_endpoint_url()
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    access_key = settings.backup_s3_access_key_id()
    secret_key = settings.backup_s3_secret_access_key()
    if access_key or secret_key:
        kwargs["aws_access_key_id"] = access_key or None
        kwargs["aws_secret_access_key"] = secret_key or None
    return boto3.client("s3", **kwargs)


def _s3_key(path: Path, prefix: str | None = None) -> str:
    from backend import settings

    base = prefix if prefix is not None else settings.backup_s3_prefix()
    base = (base or "").strip()
    if base and not base.endswith("/"):
        base = base + "/"
    return f"{base}{path.name}"


def upload_backup(
    path: str | Path,
    *,
    bucket: str | None = None,
    key: str | None = None,
    prefix: str | None = None,
    client=None,
) -> dict[str, Any]:
    """Upload a single backup archive to an S3-compatible bucket.

    Returns a small metadata dict. ``client`` may be injected for testing.
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Backup file not found: {source}")
    from backend import settings

    target_bucket = (bucket or settings.backup_s3_bucket()).strip()
    if not target_bucket:
        raise RuntimeError(
            "GRIDBALANCE_BACKUP_S3_BUCKET is not configured; set it to enable offsite backups."
        )
    if client is None:
        client = _s3_client()
    object_key = key or _s3_key(source, prefix)
    with source.open("rb") as fh:
        client.upload_fileobj(fh, target_bucket, object_key)
    return {
        "status": "uploaded",
        "bucket": target_bucket,
        "key": object_key,
        "bytes": source.stat().st_size,
        "source": str(source),
    }


# Backwards/alternative names for callers and tests.
offsite_upload = upload_backup
upload_to_s3 = upload_backup
upload_offsite = upload_backup
sync_backup_to_s3 = upload_backup


def offsite_backup(
    directory: str | Path | None = None,
    *,
    db_path: str | Path | None = None,
    database_url: str | None = None,
    compress: bool | None = None,
    keep: int | None = None,
    bucket: str | None = None,
) -> dict[str, Any]:
    """Create a local backup and upload it offsite; returns merged metadata."""
    from backend import settings

    if directory is None:
        directory = settings.backup_directory()
    if not directory:
        raise RuntimeError(
            "GRIDBALANCE_BACKUP_DIR is not configured; set it to enable backups."
        )
    from backend import settings

    result = scheduled_backup(
        directory,
        db_path=db_path,
        database_url=database_url,
        compress=(settings.backup_compressed() if compress is None else compress),
        keep=(settings.backup_keep() if keep is None else keep),
    )
    destination = Path(result["destination"])
    upload = upload_backup(destination, bucket=bucket)
    merged = dict(result)
    merged["offsite"] = upload
    merged["status"] = "created+uploaded"
    return merged


# Aliases
scheduled_offsite_backup = offsite_backup
backup_and_upload = offsite_backup
offsite_scheduled_backup = offsite_backup


def backup_checksum(path: str | Path, algorithm: str = "sha256") -> str:
    """Return a hex digest for a backup archive (streamed, memory-light)."""
    import hashlib

    h = hashlib.new(algorithm)
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_file(path: str | Path) -> str:
    return backup_checksum(path, "sha256")


def verify_backup_checksum(path: str | Path, expected: str | None = None, algorithm: str = "sha256") -> dict[str, Any]:
    """Verify a backup archive against an expected (or self-derived) checksum."""
    actual = backup_checksum(path, algorithm)
    if expected is None:
        return {"status": "computed", "algorithm": algorithm, "checksum": actual, "valid": True}
    return {
        "status": "verified" if actual == expected else "mismatch",
        "algorithm": algorithm,
        "checksum": actual,
        "expected": expected,
        "valid": actual == expected,
    }


# Aliases
verify_backup = verify_backup_checksum
verify_checksum = verify_backup_checksum
checksum_backup = backup_checksum
compute_checksum = backup_checksum


def _decompress_if_needed(source: Path) -> Path:
    """Return a (possibly temporary) decompressed path for ``source``."""
    if source.suffix != ".gz":
        return source
    tmp = Path(tempfile.mkdtemp()) / source.name[:-3]
    with gzip.open(source, "rb") as src, tmp.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    return tmp


def _sqlite_integrity(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"SQLite database not found: {path}")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0])
    finally:
        conn.close()


def restore_sqlite_backup(source: str | Path, target: str | Path, *, verify: bool = True) -> dict[str, Any]:
    """Restore a (possibly gzipped) SQLite backup into ``target``."""
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(f"Backup file not found: {src}")
    decompressed = _decompress_if_needed(src)
    try:
        if verify:
            integrity = _sqlite_integrity(decompressed)
            if integrity != "ok":
                raise RuntimeError(f"Backup integrity check failed: {integrity}")
        dst = Path(target)
        dst.parent.mkdir(parents=True, exist_ok=True)
        # Write through a temp file so a failed copy never clobbers the target.
        tmp = dst.with_suffix(dst.suffix + ".restore")
        if tmp.exists():
            tmp.unlink()
        shutil.copyfile(decompressed, tmp)
        if verify:
            integrity = _sqlite_integrity(tmp)
            if integrity != "ok":
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"Restored database integrity check failed: {integrity}")
        if dst.exists():
            dst.unlink()
        tmp.replace(dst)
        return {
            "engine": "sqlite",
            "status": "restored",
            "source": str(src),
            "target": str(dst),
            "bytes": dst.stat().st_size,
            "integrity": "ok" if verify else "unchecked",
        }
    finally:
        if decompressed != src and decompressed.exists():
            decompressed.unlink(missing_ok=True)
        if decompressed != src:
            try:
                decompressed.parent.rmdir()
            except OSError:
                pass


def restore_postgres_backup(source: str | Path, database_url: str, *, verify: bool = True) -> dict[str, Any]:
    """Restore a custom-format (optionally gzipped) PostgreSQL backup via pg_restore."""
    pg_restore = shutil.which("pg_restore")
    if pg_restore is None:
        raise RuntimeError("pg_restore is not installed; install the PostgreSQL client tools to restore.")
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(f"Backup file not found: {src}")
    decompressed = _decompress_if_needed(src)
    try:
        proc = subprocess.run(
            [pg_restore, "--clean", "--if-exists", f"--dbname={database_url}", str(decompressed)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"pg_restore failed ({proc.returncode}): {proc.stderr.strip()}")
        return {
            "engine": "postgresql",
            "status": "restored",
            "source": str(src),
            "target": database_url,
            "bytes": decompressed.stat().st_size,
            "integrity": "pg_restore",
        }
    finally:
        if decompressed != src and decompressed.exists():
            decompressed.unlink(missing_ok=True)
        if decompressed != src:
            try:
                decompressed.parent.rmdir()
            except OSError:
                pass


def restore_database(
    source: str | Path,
    target: str | Path | None = None,
    *,
    db_path: str | Path | None = None,
    database_url: str | None = None,
    verify: bool = True,
) -> dict[str, Any]:
    """Restore a backup into ``target`` (SQLite path) or ``database_url`` (PostgreSQL)."""
    resolved_url = (database_url or os.getenv("DATABASE_URL") or "").strip()
    if resolved_url.startswith("postgresql"):
        return restore_postgres_backup(source, resolved_url, verify=verify)
    resolved_target = target if target is not None else (db_path or os.getenv("GRIDBALANCE_DB_PATH") or "gridbalance.db")
    if resolved_target is None:
        raise RuntimeError("A target database path is required to restore a SQLite backup.")
    return restore_sqlite_backup(source, resolved_target, verify=verify)


# Backwards/alternative names.
restore_backup = restore_database
restore_from_backup = restore_database
restore_db = restore_database
