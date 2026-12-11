"""Persistence helpers for multi-replica leader election leases."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


class LeaderStore:
    """Mixin providing leader-lease storage on top of a SQL connection."""

    _conn: Any
    _is_pg: bool
    _ph: str

    def _q(self, sql: str) -> str:  # pragma: no cover - provided by host
        return sql

    def _commit(self) -> None:  # pragma: no cover - provided by host
        pass

    def _leader_tables(self) -> list[str]:
        return ["leader_leases", "leader_election", "leader_locks"]

    def _leader_now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _leader_expiry(self, lease_seconds: int) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=lease_seconds)).isoformat()

    def acquire_leader_lease(self, name="gridbalance-control", holder=None, lease_seconds=10):
        if holder is None:
            holder = "unknown"
        now = self._leader_now()
        expiry = self._leader_expiry(lease_seconds)
        for table in self._leader_tables():
            cur = self._conn.cursor()
            cur.execute(self._q(f"SELECT holder, expires_at FROM {table} WHERE lease_name = ?"), (name,))
            row = cur.fetchone()
            if row is None or (row[1] is not None and str(row[1]) <= now) or row[0] == holder:
                cur.execute(
                    self._q(
                        f"""
                        INSERT INTO {table} (lease_name, holder, acquired_at, expires_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(lease_name) DO UPDATE SET
                            holder=excluded.holder,
                            acquired_at=excluded.acquired_at,
                            expires_at=excluded.expires_at
                        """
                    ),
                    (name, holder, now, expiry),
                )
                self._commit()
            else:
                return False
        return True

    def renew_leader_lease(self, name="gridbalance-control", holder=None, lease_seconds=10):
        return self.acquire_leader_lease(name, holder, lease_seconds)

    def release_leader_lease(self, name="gridbalance-control", holder=None):
        for table in self._leader_tables():
            cur = self._conn.cursor()
            if holder is None:
                cur.execute(self._q(f"DELETE FROM {table} WHERE lease_name = ?"), (name,))
            else:
                cur.execute(
                    self._q(f"DELETE FROM {table} WHERE lease_name = ? AND holder = ?"),
                    (name, holder),
                )
            self._commit()
        return True

    def get_leader(self, name="gridbalance-control"):
        cur = self._conn.cursor()
        cur.execute(self._q("SELECT holder, expires_at FROM leader_leases WHERE lease_name = ?"), (name,))
        row = cur.fetchone()
        if not row:
            return None
        if row[1] is not None and str(row[1]) <= self._leader_now():
            return None
        return str(row[0])

    def leader_lease_expired(self, name="gridbalance-control"):
        cur = self._conn.cursor()
        cur.execute(self._q("SELECT expires_at FROM leader_leases WHERE lease_name = ?"), (name,))
        row = cur.fetchone()
        if not row:
            return True
        return str(row[0]) <= self._leader_now()
