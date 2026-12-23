"""Persistence mixin for the tamper-evident SHA-256 audit hash chain.

Kept out of :mod:`backend.database` so the core storage file stays inside the repository's
500-line modularity budget. Appends read the chain tail inside a write transaction so two
processes (or web workers) sharing one database can never fork the chain.
"""

from __future__ import annotations

import hashlib
from typing import Any

from shared.models import AlertEvent


class AuditStore:
    """Hash-chained audit alert log mixed into :class:`TelemetryDatabase`."""

    _is_pg: bool
    _conn: Any
    _last_audit_seq: int
    _last_audit_hash: str

    def _q(self, sql: str) -> str:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _commit(self) -> None:  # pragma: no cover - provided by the host class
        raise NotImplementedError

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

    def _audit_tail(self, cur: Any) -> tuple[int, str]:
        """Read the newest chained audit entry (caller holds the write lock/transaction)."""
        cur.execute(
            """
            SELECT chain_seq, entry_hash FROM audit_alerts
            WHERE entry_hash != ''
            ORDER BY chain_seq DESC, timestamp DESC, id DESC
            LIMIT 1
            """
        )
        row = cur.fetchone()
        if not row or row[0] is None:
            return 0, ""
        return int(row[0]), str(row[1] or "")

    def _append_audit_entry(self, cur: Any, alert: AlertEvent) -> tuple[bool, int, str]:
        """Append one hash-chained row after the current DB tail."""
        seq, prev_hash = self._audit_tail(cur)
        seq += 1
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
        return cur.rowcount != 0, seq, entry_hash

    def log_alert(self, alert: AlertEvent) -> None:
        """Append an alert atomically so concurrent workers never fork the hash chain."""
        cur = self._conn.cursor()
        if self._is_pg:
            with self._conn.transaction():
                cur.execute("SELECT pg_advisory_xact_lock(7839201)")
                inserted, seq, entry_hash = self._append_audit_entry(cur, alert)
        else:
            cur.execute("BEGIN IMMEDIATE")
            try:
                inserted, seq, entry_hash = self._append_audit_entry(cur, alert)
                self._commit()
            except Exception:
                self._conn.rollback()
                raise
        if inserted:
            self._last_audit_seq = seq
            self._last_audit_hash = entry_hash

    def verify_audit_chain(self) -> dict[str, Any]:
        """Verify SHA-256 hash chaining across persisted audit_alerts entries."""
        cur = self._conn.cursor()
        cur.execute(
            """
            SELECT id, timestamp, severity, source, operator, message, prev_hash, entry_hash
            FROM audit_alerts
            WHERE entry_hash != ''
            ORDER BY chain_seq ASC, timestamp ASC, id ASC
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
