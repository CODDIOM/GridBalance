"""Dual-mode audit & telemetry persistence (SQLite local fallback + TimescaleDB/PostgreSQL)."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from backend.agent_outcomes_db import AgentOutcomeStore
from backend.agent_settings_db import AgentSettingsStore
from backend.db_lock import lock_store_methods
from backend.leader_store import LeaderStore
from backend.migration_store import MigrationStore
from backend.rate_limit_store import RateLimitStore
from backend.retention_db import RetentionStore
from backend.settings import is_production
from shared.config import GRID_CONFIG
from shared.models import AlertEvent, SystemSnapshot, utc_now_iso

logger = logging.getLogger("gridbalance.db")

def _rounded(value: Any, digits: int) -> float | None:
    """Round a stored number, keeping ``None`` when the column was never written."""
    return None if value is None else round(float(value), digits)

class TelemetryDatabase(
    AgentOutcomeStore, AgentSettingsStore, RateLimitStore, RetentionStore, LeaderStore, MigrationStore
):
    """Stores time-series feeder snapshots, alerts, and charging sessions."""
    def __init__(self, db_path: str = "gridbalance.db", database_url: str | None = None) -> None:
        # FastAPI serves sync endpoints from a thread pool, all sharing this one connection.
        self._lock = threading.RLock()
        self.database_url = database_url if database_url is not None else os.getenv("DATABASE_URL")
        self._is_pg = False
        self._ph = "?"
        if self.database_url and self.database_url.startswith("postgresql"):
            try:
                import psycopg
                self._conn: Any = psycopg.connect(self.database_url, autocommit=True)
                self._is_pg = True
                self._ph = "%s"
                logger.info("Connected to TimescaleDB/PostgreSQL backend.")
            except Exception as exc:
                if is_production():
                    raise RuntimeError(
                        f"DATABASE_URL is set but the database is unreachable ({exc}); "
                        "refusing to fall back to local SQLite in production."
                    ) from exc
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
                message TEXT NOT NULL,
                operator TEXT NOT NULL DEFAULT 'system',
                prev_hash TEXT NOT NULL DEFAULT '',
                entry_hash TEXT NOT NULL DEFAULT '',
                chain_seq INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        for col_sql in (
            "ALTER TABLE audit_alerts ADD COLUMN operator TEXT NOT NULL DEFAULT 'system'",
            "ALTER TABLE audit_alerts ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE audit_alerts ADD COLUMN entry_hash TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE audit_alerts ADD COLUMN chain_seq INTEGER NOT NULL DEFAULT 0",
        ):
            try:
                cur.execute(col_sql)
            except Exception:
                pass
        cur.execute("SELECT chain_seq, entry_hash FROM audit_alerts ORDER BY chain_seq DESC LIMIT 1")
        tail = cur.fetchone()
        self._last_audit_seq: int = int(tail[0]) if tail and tail[0] is not None else 0
        self._last_audit_hash: str = str(tail[1]) if tail and tail[1] else ""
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
        except sqlite3.OperationalError:
            pass
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS sites (
                site_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                feeder_limit_a REAL NOT NULL,
                safety_margin_a REAL NOT NULL
            )
            """
        )
        cur.execute(
            self._q(
                """
                INSERT INTO sites (site_id, name, feeder_limit_a, safety_margin_a)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(site_id) DO NOTHING
                """
            ),
            (
                GRID_CONFIG.site_id,
                "Istanbul Aydın University · Engineering Block A",
                GRID_CONFIG.feeder_limit_a,
                GRID_CONFIG.safety_margin_a,
            ),
        )
        self._init_agent_outcomes(cur)
        self._init_agent_settings(cur)
        self._init_rate_limits(cur)
        for _table in ("leader_leases", "leader_election", "leader_locks"):
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_table} (
                    lease_name TEXT PRIMARY KEY,
                    holder TEXT NOT NULL,
                    acquired_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        now_iso = utc_now_iso()
        for ver, name in (
            (1, "001_session_cost_tl"),
            (2, "002_audit_hash_chain"),
            (3, "003_sites_registry"),
            (4, "004_agent_outcomes"),
            (5, "005_rate_limit_windows"),
            (6, "006_leader_election"),
        ):
            cur.execute(
                self._q(
                    """
                    INSERT INTO schema_migrations (version, name, applied_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(version) DO NOTHING
                    """
                ),
                (ver, name, now_iso),
            )
        if not self._is_pg:
            self._conn.commit()

    def list_migrations(self) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        cur.execute("SELECT version, name, applied_at FROM schema_migrations ORDER BY version ASC")
        return [{"version": r[0], "name": r[1], "applied_at": r[2]} for r in cur.fetchall()]

    def list_sites(self) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        cur.execute("SELECT site_id, name, feeder_limit_a, safety_margin_a FROM sites ORDER BY site_id ASC")
        return [
            {"site_id": r[0], "name": r[1], "feeder_limit_a": float(r[2]), "safety_margin_a": float(r[3])}
            for r in cur.fetchall()
        ]

    def upsert_site(self, site_id: str, name: str, feeder_limit_a: float, safety_margin_a: float = 1.0) -> None:
        if not site_id or not name:
            return
        try:
            feeder_limit_a = float(feeder_limit_a)
            safety_margin_a = float(safety_margin_a)
        except (TypeError, ValueError):
            return
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO sites (site_id, name, feeder_limit_a, safety_margin_a)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(site_id) DO UPDATE SET
                    name=excluded.name,
                    feeder_limit_a=excluded.feeder_limit_a,
                    safety_margin_a=excluded.safety_margin_a
                """
            ),
            (site_id, name, feeder_limit_a, safety_margin_a),
        )
        self._commit()

    def delete_site(self, site_id: str) -> bool:
        cur = self._conn.cursor()
        cur.execute(self._q("DELETE FROM sites WHERE site_id = ?"), (site_id,))
        self._commit()
        return cur.rowcount > 0

    def _commit(self) -> None:
        if not self._is_pg:
            self._conn.commit()

    def upsert_session(self, session: dict | None) -> None:
        if not isinstance(session, dict):
            return
        session_id = session.get("session_id")
        evse_id = session.get("evse_id")
        started_at = session.get("started_at")
        if session_id is None or evse_id is None or started_at is None:
            return
        try:
            energy_kwh = float(session.get("energy_kwh", 0.0))
            peak_current_a = float(session.get("peak_current_a", 0.0))
            throttle_events = int(session.get("throttle_events", 0))
            cost_tl = float(session.get("cost_tl", 0.0))
        except (TypeError, ValueError):
            return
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
                str(session_id),
                str(evse_id),
                str(started_at),
                session.get("ended_at"),
                energy_kwh,
                cost_tl,
                peak_current_a,
                throttle_events,
                str(session.get("status") or "charging"),
            ),
        )
        self._commit()

    def list_sessions(self, limit: int = 20, evse_id: str | None = None, status: str | None = None) -> list[dict]:
        limit = max(1, min(500, int(limit)))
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
                "energy_kwh": _rounded(r[4], 3),
                "cost_tl": _rounded(r[5], 2),
                "peak_current_a": _rounded(r[6], 1),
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

    @staticmethod
    def _compute_audit_hash(
        prev_hash: str,
        alert_id: str,
        timestamp: str,
        severity: str,
        source: str,
        operator: str,
        message: str,
    ) -> str:
        raw = f"{prev_hash}|{alert_id}|{timestamp}|{severity}|{source}|{operator}|{message}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def log_alert(self, alert: AlertEvent) -> None:
        cur = self._conn.cursor()
        seq = self._last_audit_seq + 1
        prev_hash = self._last_audit_hash
        entry_hash = self._compute_audit_hash(
            prev_hash, alert.id, alert.timestamp, alert.severity, alert.source, alert.operator, alert.message
        )
        cur.execute(
            self._q(
                """
                INSERT INTO audit_alerts (
                    id, timestamp, severity, source, message, operator, prev_hash, entry_hash, chain_seq
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """
            ),
            (
                alert.id,
                alert.timestamp,
                alert.severity,
                alert.source,
                alert.message,
                alert.operator,
                prev_hash,
                entry_hash,
                seq,
            ),
        )
        if cur.rowcount != 0:
            self._last_audit_seq = seq
            self._last_audit_hash = entry_hash
        self._commit()

    def verify_audit_chain(self) -> dict[str, Any]:
        """Verify SHA-256 hash chaining across persisted audit_alerts entries."""
        cur = self._conn.cursor()
        cur.execute(
            """
            SELECT id, timestamp, severity, source, operator, message, prev_hash, entry_hash
            FROM audit_alerts
            WHERE entry_hash != ''
            ORDER BY chain_seq ASC
            """
        )
        rows = cur.fetchall()
        expected_prev = ""
        for idx, row in enumerate(rows):
            aid, ts, sev, src, op, msg, prev_h, entry_h = row
            recomputed = self._compute_audit_hash(expected_prev, aid, ts, sev, src, op, msg)
            if prev_h != expected_prev or entry_h != recomputed:
                return {
                    "valid": False,
                    "entries_checked": idx + 1,
                    "head_hash": expected_prev or None,
                    "broken_index": idx,
                    "broken_id": aid,
                }
            expected_prev = entry_h
        return {
            "valid": True,
            "entries_checked": len(rows),
            "head_hash": expected_prev or None,
            "broken_index": None,
            "broken_id": None,
        }

    def recent_telemetry(self, limit: int = 60) -> list[dict]:
        limit = max(1, min(500, int(limit)))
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

    def ping(self) -> bool:
        """Readiness check: verify the database connection answers a trivial query."""
        try:
            cur = self._conn.cursor()
            cur.execute("SELECT 1")
            return cur.fetchone() is not None
        except Exception:  # noqa: BLE001 - readiness must report, never raise
            return False

    def close(self) -> None:
        self._conn.close()
lock_store_methods(TelemetryDatabase)
