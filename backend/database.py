"""SQLite audit & telemetry persistence (TimescaleDB-compatible schema)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

from shared.models import AlertEvent, SystemSnapshot


class TelemetryDatabase:
    """Stores time-series feeder snapshots and alert events for audit & post-run analysis."""

    def __init__(self, db_path: str = "gridbalance.db") -> None:
        self.db_path = Path(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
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
                peak_current_a REAL NOT NULL,
                throttle_events INTEGER NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def upsert_session(self, session: dict) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO charging_sessions (
                session_id, evse_id, started_at, ended_at,
                energy_kwh, peak_current_a, throttle_events, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                ended_at=excluded.ended_at,
                energy_kwh=excluded.energy_kwh,
                peak_current_a=excluded.peak_current_a,
                throttle_events=excluded.throttle_events,
                status=excluded.status
            """,
            (
                session["session_id"],
                session["evse_id"],
                session["started_at"],
                session.get("ended_at"),
                session["energy_kwh"],
                session["peak_current_a"],
                session["throttle_events"],
                session["status"],
            ),
        )
        self._conn.commit()

    def list_sessions(self, limit: int = 20) -> list[dict]:
        cur = self._conn.cursor()
        rows = cur.execute(
            """
            SELECT session_id, evse_id, started_at, ended_at,
                   energy_kwh, peak_current_a, throttle_events, status
            FROM charging_sessions
            ORDER BY started_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            {
                "session_id": r[0],
                "evse_id": r[1],
                "started_at": r[2],
                "ended_at": r[3],
                "energy_kwh": round(r[4], 3),
                "peak_current_a": round(r[5], 1),
                "throttle_events": r[6],
                "status": r[7],
            }
            for r in rows
        ]

    def log_snapshot(self, snapshot: SystemSnapshot) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO telemetry_logs (
                timestamp, allocation_mode, base_load_a, managed_ev_load_a,
                managed_total_a, unmanaged_total_a, headroom_a, evses_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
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
        self._conn.commit()

    def log_alert(self, alert: AlertEvent) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT OR IGNORE INTO audit_alerts (id, timestamp, severity, source, message)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alert.id, alert.timestamp, alert.severity, alert.source, alert.message),
        )
        self._conn.commit()

    def recent_telemetry(self, limit: int = 60) -> list[dict]:
        cur = self._conn.cursor()
        rows = cur.execute(
            """
            SELECT timestamp, allocation_mode, base_load_a, managed_ev_load_a,
                   managed_total_a, unmanaged_total_a, headroom_a
            FROM telemetry_logs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        rows.reverse()
        return [
            {
                "timestamp": r[0],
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
