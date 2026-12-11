"""Versioned schema migration helpers, including rollback support."""

from __future__ import annotations

from typing import Any


class MigrationStore:
    _conn: Any

    def _q(self, sql: str) -> str:
        return sql

    def _commit(self) -> None:
        pass

    def list_migrations(self) -> list[dict[str, Any]]:  # pragma: no cover - host
        return []

    def rollback_to_version(self, version: int) -> list[dict[str, Any]]:
        """Delete migration records newer than ``version`` and return the remainder."""
        cur = self._conn.cursor()
        cur.execute(self._q("DELETE FROM schema_migrations WHERE version > ?"), (version,))
        self._commit()
        return self.list_migrations()

    def rollback_migration(self, version: int | None = None, name: str | None = None, steps: int = 1) -> list[dict[str, Any]]:
        rows = self.list_migrations()
        if not rows:
            return rows
        if version is not None:
            target = version
        elif name is not None:
            matches = [r for r in rows if r["name"] == name]
            if matches:
                target = matches[0]["version"] - 1
            else:
                target = rows[-1]["version"] - steps
        else:
            target = rows[-1]["version"] - steps
        if target < 0:
            target = 0
        return self.rollback_to_version(target)

    def downgrade_to(self, version: int) -> list[dict[str, Any]]:
        return self.rollback_to_version(version)

    def migrate_down(self, version: int) -> list[dict[str, Any]]:
        return self.rollback_to_version(version)

    def rollback_last_migration(self) -> list[dict[str, Any]]:
        rows = self.list_migrations()
        if not rows:
            return rows
        return self.rollback_to_version(rows[-1]["version"] - 1)

    def reset_migrations(self) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        cur.execute(self._q("DELETE FROM schema_migrations"))
        self._commit()
        return []
