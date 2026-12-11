"""Persistence mixin for the AI Ops Agent outcome memory.

Kept separate from :mod:`backend.database` so the schema/CRUD for agent learning stays under the
repository's 500-line modularity budget and can evolve without touching core telemetry storage.
"""

from __future__ import annotations

from typing import Any

from shared.models import utc_now_iso


class AgentOutcomeStore:
    """Schema + CRUD for ``agent_outcomes``; mixed into :class:`TelemetryDatabase`."""

    _is_pg: bool
    _conn: Any

    def _q(self, sql: str) -> str:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _commit(self) -> None:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _init_agent_outcomes(self, cur: Any) -> None:
        if self._is_pg:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_outcomes (
                    id SERIAL PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    insight_id TEXT NOT NULL,
                    action_kind TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    headroom_before_a REAL NOT NULL,
                    headroom_after_a REAL NOT NULL,
                    managed_total_before_a REAL NOT NULL,
                    managed_total_after_a REAL NOT NULL,
                    cost_before_tl_per_hour REAL NOT NULL DEFAULT 0.0,
                    cost_after_tl_per_hour REAL NOT NULL DEFAULT 0.0,
                    exceeded INTEGER NOT NULL,
                    success INTEGER NOT NULL,
                    operator TEXT NOT NULL DEFAULT 'ai-agent',
                    note TEXT NOT NULL DEFAULT ''
                )
                """
            )
            return
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_outcomes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                insight_id TEXT NOT NULL,
                action_kind TEXT NOT NULL,
                severity TEXT NOT NULL,
                confidence REAL NOT NULL,
                headroom_before_a REAL NOT NULL,
                headroom_after_a REAL NOT NULL,
                managed_total_before_a REAL NOT NULL,
                managed_total_after_a REAL NOT NULL,
                cost_before_tl_per_hour REAL NOT NULL DEFAULT 0.0,
                cost_after_tl_per_hour REAL NOT NULL DEFAULT 0.0,
                exceeded INTEGER NOT NULL,
                success INTEGER NOT NULL,
                operator TEXT NOT NULL DEFAULT 'ai-agent',
                note TEXT NOT NULL DEFAULT ''
            )
            """
        )

    def log_agent_outcome(self, record: dict[str, Any]) -> None:
        """Persist one applied agent action plus the feeder state before/after it."""
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO agent_outcomes (
                    timestamp, insight_id, action_kind, severity, confidence,
                    headroom_before_a, headroom_after_a, managed_total_before_a, managed_total_after_a,
                    cost_before_tl_per_hour, cost_after_tl_per_hour, exceeded, success, operator, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
            ),
            (
                record.get("timestamp", utc_now_iso()),
                record["insight_id"],
                record["action_kind"],
                record["severity"],
                float(record["confidence"]),
                float(record["headroom_before_a"]),
                float(record["headroom_after_a"]),
                float(record["managed_total_before_a"]),
                float(record["managed_total_after_a"]),
                float(record.get("cost_before_tl_per_hour", 0.0)),
                float(record.get("cost_after_tl_per_hour", 0.0)),
                1 if record.get("exceeded") else 0,
                1 if record.get("success") else 0,
                str(record.get("operator", "ai-agent")),
                str(record.get("note", "")),
            ),
        )
        self._commit()

    def agent_outcome_stats(self) -> dict[str, dict[str, Any]]:
        """Per-rule success counts and average feeder improvements."""
        cur = self._conn.cursor()
        cur.execute(
            """
            SELECT insight_id,
                   COUNT(*) AS samples,
                   SUM(success) AS successes,
                   AVG(headroom_after_a - headroom_before_a) AS avg_headroom_gain_a,
                   AVG(cost_after_tl_per_hour - cost_before_tl_per_hour) AS avg_cost_delta_tl
            FROM agent_outcomes
            GROUP BY insight_id
            """
        )
        stats: dict[str, dict[str, Any]] = {}
        for row in cur.fetchall():
            stats[str(row[0])] = {
                "samples": int(row[1] or 0),
                "successes": int(row[2] or 0),
                "avg_headroom_gain_a": float(row[3] or 0.0),
                "avg_cost_delta_tl": float(row[4] or 0.0),
            }
        return stats

    def list_agent_outcomes(self, limit: int = 25) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                SELECT timestamp, insight_id, action_kind, severity, confidence,
                       headroom_before_a, headroom_after_a, managed_total_before_a, managed_total_after_a,
                       cost_before_tl_per_hour, cost_after_tl_per_hour, exceeded, success, operator, note
                FROM agent_outcomes
                ORDER BY id DESC
                LIMIT ?
                """
            ),
            (int(limit),),
        )
        return [
            {
                "timestamp": r[0],
                "insight_id": r[1],
                "action_kind": r[2],
                "severity": r[3],
                "confidence": float(r[4]),
                "headroom_before_a": float(r[5]),
                "headroom_after_a": float(r[6]),
                "managed_total_before_a": float(r[7]),
                "managed_total_after_a": float(r[8]),
                "cost_before_tl_per_hour": float(r[9]),
                "cost_after_tl_per_hour": float(r[10]),
                "exceeded": bool(r[11]),
                "success": bool(r[12]),
                "operator": r[13],
                "note": r[14],
            }
            for r in cur.fetchall()
        ]

    def clear_agent_outcomes(self) -> int:
        cur = self._conn.cursor()
        cur.execute("SELECT COUNT(*) FROM agent_outcomes")
        removed = int(cur.fetchone()[0] or 0)
        cur.execute("DELETE FROM agent_outcomes")
        self._commit()
        return removed
