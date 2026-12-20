"""Per-EVSE charging session lifecycle and cost/energy tracker."""

from __future__ import annotations

import math
import uuid

from backend.database import TelemetryDatabase
from shared.config import GRID_CONFIG
from shared.models import EVSEStatus, EVSETelemetry, utc_now_iso


class SessionManager:
    """Tracks active and completed EVSE charging sessions with kWh & TL cost."""

    def __init__(self, db: TelemetryDatabase) -> None:
        self.db = db
        self.active_sessions: dict[str, dict] = {}

    def update(
        self,
        evse: EVSETelemetry,
        new_limit: float,
        changed: bool,
        tariff_rate_tl: float,
    ) -> None:
        try:
            power_kw = float(evse.power_kw)
            tariff = float(tariff_rate_tl)
            limit = float(new_limit)
            current = float(evse.current_a)
        except (TypeError, ValueError):
            return
        if not all(math.isfinite(v) for v in (power_kw, tariff, limit, current)):
            return
        if evse.connected_vehicle and evse.status == EVSEStatus.CHARGING:
            sess = self.active_sessions.get(evse.evse_id)
            if sess is None:
                sess = {
                    "session_id": f"{evse.evse_id}-{str(uuid.uuid4())[:6]}",
                    "evse_id": evse.evse_id,
                    "started_at": utc_now_iso(),
                    "ended_at": None,
                    "energy_kwh": 0.0,
                    "cost_tl": 0.0,
                    "peak_current_a": current,
                    "throttle_events": 0,
                    "status": "active",
                }
                self.active_sessions[evse.evse_id] = sess

            tick_kwh = (power_kw * GRID_CONFIG.control_loop_interval_s) / 3600.0
            sess["energy_kwh"] = round(sess.get("energy_kwh", 0.0) + tick_kwh, 4)
            sess["cost_tl"] = round(sess.get("cost_tl", 0.0) + tick_kwh * tariff, 4)
            sess["peak_current_a"] = max(sess.get("peak_current_a", current), current)
            if limit < GRID_CONFIG.evse_max_current_a and changed:
                sess["throttle_events"] = int(sess.get("throttle_events", 0)) + 1
            try:
                self.db.upsert_session(sess)
            except Exception:  # noqa: BLE001 - session persistence is best-effort
                return
        elif not evse.connected_vehicle and evse.evse_id in self.active_sessions:
            sess = self.active_sessions.pop(evse.evse_id)
            sess["ended_at"] = utc_now_iso()
            sess["status"] = "completed"
            try:
                self.db.upsert_session(sess)
            except Exception:  # noqa: BLE001
                return
