"""Database-backed fixed-window rate limiting shared by every process/worker.

The previous limiter kept counters in a process-local ``defaultdict``, so running
``uvicorn --workers N`` multiplied the effective quota by N. This mixin stores one
counter per ``(client_key, minute_window)`` in the same SQLite/PostgreSQL database as
telemetry, using an atomic upsert so concurrent workers cannot under-count.

The table is intentionally tiny: rows older than a few minutes are pruned on every hit.
"""

from __future__ import annotations

import time
from typing import Any


class RateLimitStore:
    """Schema + atomic counter for ``rate_limit_windows``; mixed into TelemetryDatabase."""

    _is_pg: bool
    _conn: Any

    def _q(self, sql: str) -> str:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _init_rate_limits(self, cur: Any) -> None:
        if self._is_pg:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS rate_limit_windows (
                    client_key TEXT NOT NULL,
                    window_start BIGINT NOT NULL,
                    hits INTEGER NOT NULL,
                    PRIMARY KEY (client_key, window_start)
                )
                """
            )
            return
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS rate_limit_windows (
                client_key TEXT NOT NULL,
                window_start INTEGER NOT NULL,
                hits INTEGER NOT NULL,
                PRIMARY KEY (client_key, window_start)
            )
            """
        )

    def hit_rate_limit(
        self, client_key: str, limit_rpm: int, now: float | None = None
    ) -> tuple[bool, int]:
        """Atomically count one hit; return ``(allowed, retry_after_seconds)``."""
        if limit_rpm <= 0:
            return True, 0
        timestamp = time.time() if now is None else now
        window = int(timestamp // 60)
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO rate_limit_windows (client_key, window_start, hits)
                VALUES (?, ?, 1)
                ON CONFLICT(client_key, window_start)
                DO UPDATE SET hits = rate_limit_windows.hits + 1
                RETURNING hits
                """
            ),
            (client_key, window),
        )
        row = cur.fetchone()
        hits = int(row[0]) if row else 1
        if hits == 1:
            # Cheap housekeeping only on the first hit of a window.
            cur.execute(
                self._q("DELETE FROM rate_limit_windows WHERE window_start < ?"),
                (window - 5,),
            )
        if not self._is_pg:
            self._conn.commit()
        retry_after = max(1, 60 - int(timestamp % 60))
        return hits <= limit_rpm, retry_after

    def clear_rate_limits(self) -> None:
        """Drop all counters (tests and emergency operator tooling)."""
        cur = self._conn.cursor()
        cur.execute("DELETE FROM rate_limit_windows")
        if not self._is_pg:
            self._conn.commit()
