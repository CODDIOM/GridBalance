"""CLI: back up the GridBalance-IoT database.

Examples:
    uv run python scripts/backup_db.py --output backups/gridbalance.db
    uv run python scripts/backup_db.py --output backups/gridbalance.db.gz --gzip
    DATABASE_URL=postgresql://... uv run python scripts/backup_db.py --output backups/gb.dump
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.backup import backup_database  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Back up the GridBalance-IoT database.")
    parser.add_argument("--output", required=True, help="Destination file path.")
    parser.add_argument("--db", help="SQLite source path (default: GRIDBALANCE_DB_PATH).")
    parser.add_argument("--database-url", help="PostgreSQL URL (default: DATABASE_URL).")
    parser.add_argument("--gzip", action="store_true", help="Compress the backup with gzip.")
    args = parser.parse_args(argv)
    result = backup_database(
        args.output,
        db_path=args.db,
        database_url=args.database_url,
        compress=args.gzip,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
