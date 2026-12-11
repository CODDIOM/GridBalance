"""Restore a GridBalance-IoT database backup.

Usage:
    python scripts/restore_db.py <backup-file> [--target PATH] [--database-url URL]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.backup import restore_database


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore a GridBalance-IoT backup")
    parser.add_argument("backup", help="Path to the backup archive")
    parser.add_argument("--target", help="Target SQLite database path")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"), help="Target PostgreSQL URL")
    parser.add_argument("--no-verify", action="store_true", help="Skip integrity verification")
    args = parser.parse_args()

    result = restore_database(
        args.backup,
        target=args.target,
        database_url=args.database_url,
        verify=not args.no_verify,
    )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
