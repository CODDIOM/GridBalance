"""Regression: operator manual_cap_a must survive EVSE telemetry ticks.

Edge devices do not report manual_cap_a, so on_evse_telemetry must preserve
the operator-pinned value instead of resetting it to None.
"""

from backend.control_core import ControlCoreState


def test_manual_cap_survives_evse_telemetry_update() -> None:
    core = ControlCoreState(db_path=":memory:")
    try:
        core.evses["evse-1"].manual_cap_a = 16.0
        assert core.evses["evse-1"].manual_cap_a == 16.0

        payload = {
            "evse_id": "evse-1",
            "status": "charging",
            "current_a": 12.0,
            "power_kw": 8.0,
            "soc_pct": 55.0,
            "target_soc_pct": 80.0,
            "departure_minutes": 120,
            "priority": 1,
            "phases": 3,
            "assigned_phase": "L1",
            "v2g_enabled": False,
            "v2g_discharge_a": 0.0,
            "allocated_limit_a": 32.0,
            "manual_cap_a": None,
            "connected_vehicle": True,
        }
        core.on_evse_telemetry("evse-1", payload)

        assert core.evses["evse-1"].manual_cap_a == 16.0
    finally:
        core.db.close()


def test_manual_cap_cleared_by_operator_survives_telemetry() -> None:
    core = ControlCoreState(db_path=":memory:")
    try:
        core.evses["evse-2"].manual_cap_a = None
        payload = {
            "evse_id": "evse-2",
            "status": "idle",
            "current_a": 0.0,
            "power_kw": 0.0,
            "soc_pct": 40.0,
            "target_soc_pct": 80.0,
            "departure_minutes": 120,
            "priority": 1,
            "phases": 3,
            "assigned_phase": "L1",
            "v2g_enabled": False,
            "v2g_discharge_a": 0.0,
            "allocated_limit_a": 32.0,
            "manual_cap_a": None,
            "connected_vehicle": False,
        }
        core.on_evse_telemetry("evse-2", payload)
        assert core.evses["evse-2"].manual_cap_a is None
    finally:
        core.db.close()
