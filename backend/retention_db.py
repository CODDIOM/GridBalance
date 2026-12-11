"""Retention pruning for operational history.

The 2-second control loop writes one telemetry row per cycle (~43k rows/day), so an
unbounded database eventually fills the volume. This mixin deletes history older than
the configured windows while preserving the SHA-256 audit chain (alerts are never pruned
here) and any still-running sessions.

``0`` days disables pruning for that table.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


class RetentionStore:
    """Time-based cleanup for telemetry, completed sessions and agent outcomes."""

    _is_pg: bool
    _conn: Any

    def _q(self, sql: str) -> str:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _commit(self) -> None:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    @staticmethod
    def _cutoff(days: int, now: datetime | None = None) -> str:
        reference = now or datetime.now(timezone.utc)
        return (reference - timedelta(days=days)).isoformat()

    def _delete_older_than(self, table: str, column: str, cutoff: str, extra: str = "") -> int:
        cur = self._conn.cursor()
        where = f"{column} < ?" + (f" AND {extra}" if extra else "")
        cur.execute(self._q(f"DELETE FROM {table} WHERE {where}"), (cutoff,))
        return int(cur.rowcount or 0)

    def prune_retention(
        self,
        telemetry_days: int = 7,
        session_days: int = 365,
        agent_days: int = 90,
        now: datetime | None = None,
    ) -> dict[str, int]:
        """Delete rows older than each window and return the per-table counts."""
        deleted = {"telemetry_logs": 0, "charging_sessions": 0, "agent_outcomes": 0}
        if telemetry_days > 0:
            deleted["telemetry_logs"] = self._delete_older_than(
                "telemetry_logs", "timestamp", self._cutoff(telemetry_days, now)
            )
        if session_days > 0:
            # Keep running sessions; only completed sessions have an ended_at.
            deleted["charging_sessions"] = self._delete_older_than(
                "charging_sessions", "ended_at", self._cutoff(session_days, now), extra="ended_at IS NOT NULL"
            )
        if agent_days > 0:
            deleted["agent_outcomes"] = self._delete_older_than(
                "agent_outcomes", "timestamp", self._cutoff(agent_days, now)
            )
        self._commit()
        return deleted
