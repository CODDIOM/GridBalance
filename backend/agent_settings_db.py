"""Persistence mixin for small AI Ops Agent settings (today: the autonomy mode).

Kept out of :mod:`backend.database` so the core storage file stays inside the repository's
500-line modularity budget, and so a site keeps its chosen Autopilot mode across restarts.
"""

from __future__ import annotations

from typing import Any, Optional

from shared.models import utc_now_iso


class AgentSettingsStore:
    """Schema + CRUD for ``agent_settings``; mixed into :class:`TelemetryDatabase`."""

    _is_pg: bool
    _conn: Any

    def _q(self, sql: str) -> str:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _commit(self) -> None:  # pragma: no cover - provided by the host class
        raise NotImplementedError

    def _init_agent_settings(self, cur: Any) -> None:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

    def get_agent_setting(self, key: str) -> Optional[str]:
        """Read one stored value, or ``None`` when it was never written."""
        cur = self._conn.cursor()
        cur.execute(self._q("SELECT setting_value FROM agent_settings WHERE setting_key = ?"), (key,))
        row = cur.fetchone()
        return str(row[0]) if row and row[0] is not None else None

    def set_agent_setting(self, key: str, value: str) -> None:
        """Store one value, replacing the previous one."""
        cur = self._conn.cursor()
        cur.execute(
            self._q(
                """
                INSERT INTO agent_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value=excluded.setting_value,
                    updated_at=excluded.updated_at
                """
            ),
            (key, str(value), utc_now_iso()),
        )
        self._commit()
