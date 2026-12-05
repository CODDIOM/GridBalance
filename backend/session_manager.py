"""Per-EVSE charging session lifecycle and cost/energy tracker."""

from __future__ import annotations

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
                    "peak_current_a": evse.current_a,
                    "throttle_events": 0,
                    "status": "active",
                }
                self.active_sessions[evse.evse_id] = sess

            tick_kwh = (evse.power_kw * GRID_CONFIG.control_loop_interval_s) / 3600.0
            sess["energy_kwh"] = round(sess["energy_kwh"] + tick_kwh, 4)
            sess["cost_tl"] = round(sess.get("cost_tl", 0.0) + tick_kwh * tariff_rate_tl, 4)
            sess["peak_current_a"] = max(sess["peak_current_a"], evse.current_a)
            if new_limit < GRID_CONFIG.evse_max_current_a and changed:
                sess["throttle_events"] += 1
            self.db.upsert_session(sess)
        elif not evse.connected_vehicle and evse.evse_id in self.active_sessions:
            sess = self.active_sessions.pop(evse.evse_id)
            sess["ended_at"] = utc_now_iso()
            sess["status"] = "completed"
            self.db.upsert_session(sess)
