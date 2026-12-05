"""Dual-mode audit & telemetry persistence (SQLite local fallback + TimescaleDB/PostgreSQL)."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

from shared.models import AlertEvent, SystemSnapshot

logger = logging.getLogger("gridbalance.db")


class TelemetryDatabase:
    """Stores time-series feeder snapshots, alerts, and charging sessions."""

    def __init__(self, db_path: str = "gridbalance.db", database_url: str | None = None) -> None:
        self.database_url = database_url if database_url is not None else os.getenv("DATABASE_URL")
        self._is_pg = False
        self._ph = "?"

        if self.database_url and self.database_url.startswith("postgresql"):
            try:
                import psycopg  # type: ignore

                self._conn: Any = psycopg.connect(self.database_url, autocommit=True)
                self._is_pg = True
                self._ph = "%s"
                logger.info("Connected to TimescaleDB/PostgreSQL backend.")
            except Exception as exc:
                logger.warning("TimescaleDB unavailable (%s); falling back to SQLite.", exc)

        if not self._is_pg:
            target = ":memory:" if db_path == ":memory:" else str(Path(db_path))
            self.db_path = Path(db_path) if db_path != ":memory:" else None
            self._conn = sqlite3.connect(target, check_same_thread=False)

        self._init_schema()

    def _q(self, sql: str) -> str:
        return sql.replace("?", self._ph) if self._is_pg else sql

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        if self._is_pg:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_logs (
                    timestamp TIMESTAMPTZ NOT NULL,
                    allocation_mode TEXT NOT NULL,
                    base_load_a DOUBLE PRECISION NOT NULL,
                    managed_ev_load_a DOUBLE PRECISION NOT NULL,
                    managed_total_a DOUBLE PRECISION NOT NULL,
                    unmanaged_total_a DOUBLE PRECISION NOT NULL,
                    headroom_a DOUBLE PRECISION NOT NULL,
                    evses_json TEXT NOT NULL
                )
                """
            )
            try:
                cur.execute("SELECT create_hypertable('telemetry_logs', 'timestamp', if_not_exists => TRUE)")
            except Exception as exc:
                logger.debug("Hypertable creation skipped: %s", exc)
        else:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    allocation_mode TEXT NOT NULL,
                    base_load_a REAL NOT NULL,
                    managed_ev_load_a REAL NOT NULL,
                    managed_total_a REAL NOT NULL,
                    unmanaged_total_a REAL NOT NULL,
                    headroom_a REAL NOT NULL,
                    evses_json TEXT NOT NULL
                )
                """
            )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_alerts (
                id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                severity TEXT NOT NULL,
                source TEXT NOT NULL,
                message TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS charging_sessions (
                session_id TEXT PRIMARY KEY,
                evse_id TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                energy_kwh REAL NOT NULL,
                cost_tl REAL NOT NULL DEFAULT 0.0,
                peak_current_a REAL NOT NULL,
                throttle_events INTEGER NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        try:
            cur.execute("ALTER TABLE charging_sessions ADD COLUMN cost_tl REAL NOT NULL DEFAULT 0.0")
        except Exception:
            pass
        if not self._is_pg:
            self._conn.commit()

    def _commit(self) -> None:
        if not self._is_pg:
            self._conn.commit()

    def upsert_session(self, session: dict) -> None:
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO charging_sessions (
                    session_id, evse_id, started_at, ended_at,
                    energy_kwh, cost_tl, peak_current_a, throttle_events, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    ended_at=excluded.ended_at,
                    energy_kwh=excluded.energy_kwh,
                    cost_tl=excluded.cost_tl,
                    peak_current_a=excluded.peak_current_a,
                    throttle_events=excluded.throttle_events,
                    status=excluded.status
                """
            ),
            (
                session["session_id"],
                session["evse_id"],
                session["started_at"],
                session.get("ended_at"),
                session["energy_kwh"],
                session.get("cost_tl", 0.0),
                session["peak_current_a"],
                session["throttle_events"],
                session["status"],
            ),
        )
        self._commit()

    def list_sessions(
        self,
        limit: int = 20,
        evse_id: str | None = None,
        status: str | None = None,
    ) -> list[dict]:
        cur = self._conn.cursor()
        clauses: list[str] = []
        params: list[Any] = []
        if evse_id:
            clauses.append("evse_id = ?")
            params.append(evse_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        cur.execute(
            self._q(
                f"""
                SELECT session_id, evse_id, started_at, ended_at,
                       energy_kwh, cost_tl, peak_current_a, throttle_events, status
                FROM charging_sessions
                {where_sql}
                ORDER BY started_at DESC
                LIMIT ?
                """
            ),
            tuple(params),
        )
        rows = cur.fetchall()
        return [
            {
                "session_id": r[0],
                "evse_id": r[1],
                "started_at": r[2],
                "ended_at": r[3],
                "energy_kwh": round(r[4], 3),
                "cost_tl": round(r[5], 2),
                "peak_current_a": round(r[6], 1),
                "throttle_events": r[7],
                "status": r[8],
            }
            for r in rows
        ]

    def log_snapshot(self, snapshot: SystemSnapshot) -> None:
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO telemetry_logs (
                    timestamp, allocation_mode, base_load_a, managed_ev_load_a,
                    managed_total_a, unmanaged_total_a, headroom_a, evses_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """
            ),
            (
                snapshot.timestamp,
                snapshot.allocation_mode.value,
                snapshot.base_load_a,
                snapshot.managed_ev_load_a,
                snapshot.managed_total_a,
                snapshot.unmanaged_total_a,
                snapshot.headroom_a,
                json.dumps([e.model_dump() for e in snapshot.evses]),
            ),
        )
        self._commit()

    def log_alert(self, alert: AlertEvent) -> None:
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO audit_alerts (id, timestamp, severity, source, message)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """
            ),
            (alert.id, alert.timestamp, alert.severity, alert.source, alert.message),
        )
        self._commit()

    def recent_telemetry(self, limit: int = 60) -> list[dict]:
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                SELECT timestamp, allocation_mode, base_load_a, managed_ev_load_a,
                       managed_total_a, unmanaged_total_a, headroom_a
                FROM telemetry_logs
                ORDER BY timestamp DESC
                LIMIT ?
                """
            ),
            (limit,),
        )
        rows = cur.fetchall()
        rows.reverse()
        return [
            {
                "timestamp": str(r[0]),
                "allocation_mode": r[1],
                "base_load_a": r[2],
                "managed_ev_load_a": r[3],
                "managed_total_a": r[4],
                "unmanaged_total_a": r[5],
                "headroom_a": r[6],
            }
            for r in rows
        ]

    def close(self) -> None:
        self._conn.close()
