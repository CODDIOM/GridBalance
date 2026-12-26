"""Tests for the OCPP 2.0.1 smart-charging profile engine and its load-balancer integration."""

from __future__ import annotations

import json
import time
from typing import Any

from backend.control_core import ControlCoreState
from backend.load_balancer import LoadBalancer
from backend.ocpp_smart_charging import ProfileStore, limit_to_amps, validate_charging_profile
from backend.ocpp_ws import process_ocpp_frame
from shared.config import GridConfig
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry


def _profile(
    profile_id: int = 1,
    stack: int = 1,
    purpose: str = "TxDefaultProfile",
    limit: float = 16.0,
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "chargingProfileId": profile_id,
        "stackLevel": stack,
        "chargingProfilePurpose": purpose,
        "chargingProfileKind": "Absolute",
        "chargingSchedule": {
            "chargingRateUnit": "A",
            "chargingSchedulePeriod": [{"startPeriod": 0, "limit": limit, "numberPhases": 3}],
        },
    }
    data.update(extra)
    return data


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: dict[str, Any]) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def _active_evse(evse_id: str, **extra: Any) -> EVSETelemetry:
    data: dict[str, Any] = {
        "evse_id": evse_id,
        "status": EVSEStatus.CHARGING,
        "current_a": 16.0,
        "power_kw": 11.0,
        "soc_pct": 40.0 + int(evse_id.split("-")[-1]) * 5,
        "priority": 1,
        "phases": 3,
        "assigned_phase": "L1",
        "connected_vehicle": True,
        "allocated_limit_a": 16.0,
    }
    data.update(extra)
    return EVSETelemetry(**data)


def test_profile_validation_enforces_iec_bounds_and_rate_unit_conversion() -> None:
    assert round(limit_to_amps(16.0, "A", 3), 1) == 16.0
    assert round(limit_to_amps(11085.0, "W", 3), 1) == 16.0
    assert round(limit_to_amps(3696.0, "W", 1), 1) == 16.0
    assert round(limit_to_amps(11085.0, "W", 1), 1) > 32.0

    ok, reason, prof = validate_charging_profile(_profile(limit=16.0), 1)
    assert ok and reason == "" and prof is not None
    assert prof["periods"][0]["limit_a"] == 16.0 and prof["chargingRateUnit"] == "A"

    # Unsorted periods are normalised; units W are stored as A.
    watt_profile = _profile(
        limit=11085.0,
    )
    watt_profile["chargingSchedule"] = {
        "chargingRateUnit": "W",
        "chargingSchedulePeriod": [
            {"startPeriod": 1800, "limit": 6000.0, "numberPhases": 3},
            {"startPeriod": 0, "limit": 11085.0, "numberPhases": 3},
        ],
    }
    ok, _, prof = validate_charging_profile(watt_profile, 1)
    assert ok and prof is not None
    assert [p["startPeriod"] for p in prof["periods"]] == [0, 1800]
    assert prof["periods"][0]["limit_a"] == 16.0 and prof["periods"][1]["limit_a"] == 8.7

    # 0 A (pause) and the 6-32 A envelope are accepted; sub-6 A and >32 A are rejected.
    assert validate_charging_profile(_profile(limit=0.0), 1)[0] is True
    assert validate_charging_profile(_profile(limit=6.0), 1)[0] is True
    assert validate_charging_profile(_profile(limit=32.0), 1)[0] is True
    for bad_limit in (1.0, 3.0, 5.9, 32.5, -1.0):
        ok, reason, prof = validate_charging_profile(_profile(limit=bad_limit), 1)
        assert not ok and prof is None and reason

    bad_cases: list[Any] = [
        {"chargingProfileId": 0},
        {**_profile(), "stackLevel": 10},
        {**_profile(), "chargingProfilePurpose": "Unknown"},
        {**_profile(), "chargingProfileKind": "Weird"},
        {**_profile(), "validFrom": "not-a-date"},
        {**_profile(), "validTo": "2000-01-01T00:00:00Z"},
        {**_profile(), "validFrom": "2030-01-01T00:00:00Z", "validTo": "2029-01-01T00:00:00Z"},
        {"chargingProfileId": 1, "chargingSchedule": {"chargingRateUnit": "kWh", "chargingSchedulePeriod": []}},
        {
            "chargingProfileId": 1,
            "chargingSchedule": {
                "chargingRateUnit": "A",
                "chargingSchedulePeriod": [{"startPeriod": 0, "limit": 8}, {"startPeriod": 0, "limit": 10}],
            },
        },
        "not-an-object",
    ]
    for bad in bad_cases:
        ok, reason, prof = validate_charging_profile(bad, 1)
        assert not ok and prof is None and reason


def test_profile_store_stack_precedence_and_expiry() -> None:
    store = ProfileStore()
    ok, _, p1 = validate_charging_profile(_profile(1, stack=1, limit=12.0), 1)
    ok2, _, p2 = validate_charging_profile(_profile(2, stack=2, limit=18.0), 1)
    ok3, _, p3 = validate_charging_profile(_profile(3, stack=5, purpose="ChargingStationMaxProfile", limit=10.0), 1)
    assert ok and ok2 and ok3 and p1 and p2 and p3
    now = time.time()
    assert store.set("evse-1", p1)[0]
    assert store.set("evse-1", p2)[0]
    # Same purpose: higher stack replaces lower stack (18 A wins over 12 A).
    assert store.active("evse-1", now_ts=now + 1)[0] == 18.0
    # Different purpose: the composite cap is the minimum across purposes (10 A station max).
    assert store.set("evse-1", p3)[0]
    cap, controlling = store.active("evse-1", now_ts=now + 1)
    assert cap == 10.0 and controlling is not None and controlling["chargingProfilePurpose"] == "ChargingStationMaxProfile"
    # Replacing the same connector/stack/purpose keeps only the newest profile id.
    ok4, _, p4 = validate_charging_profile(_profile(4, stack=2, limit=22.0), 1)
    assert ok4 and p4 and store.set("evse-1", p4)[0]
    ids = {p["chargingProfileId"] for p in store.profiles("evse-1")}
    assert ids == {1, 3, 4}
    assert store.active("evse-1", now_ts=now + 1)[0] == 10.0

    # Future validFrom profiles are inactive until their start, then expire after validTo.
    base = time.time()
    future = _profile(9, stack=9, limit=8.0, validFrom="2099-01-01T00:00:00Z", validTo="2099-06-01T00:00:00Z")
    ok5, _, p5 = validate_charging_profile(future, 1)
    assert ok5 and p5
    assert store.set("evse-2", p5)[0]
    future_ts = 4070908800.0  # 2099-01-01
    assert store.active("evse-2", now_ts=base)[0] is None
    assert store.active("evse-2", now_ts=future_ts + 10)[0] == 8.0

    short = _profile(10, limit=12.0, validTo="2030-01-01T00:00:00Z")
    ok6, _, p6 = validate_charging_profile(short, 1)
    assert ok6 and p6 and store.set("evse-2", p6)[0]
    assert store.active("evse-2", now_ts=base + 2)[0] == 12.0
    assert store.active("evse-2", now_ts=future_ts + 10)[0] == 8.0
    assert store.active("evse-2", now_ts=4102444800.0)[0] is None


def test_profile_schedule_periods_and_composite_schedule() -> None:
    store = ProfileStore()
    now = 1_800_000_000.0
    raw = _profile(1, limit=20.0)
    raw["chargingSchedule"]["chargingSchedulePeriod"] = [
        {"startPeriod": 0, "limit": 20, "numberPhases": 3},
        {"startPeriod": 1800, "limit": 12, "numberPhases": 3},
        {"startPeriod": 3600, "limit": 12, "numberPhases": 3},
    ]
    ok, _, prof = validate_charging_profile(raw, 1)
    assert ok and prof
    prof["validFromTs"] = None
    prof["installedTs"] = now
    prof["installedAt"] = "2027-01-15T08:00:00Z"
    store.set("evse-1", prof)
    assert store.active("evse-1", now_ts=now + 10)[0] == 20.0
    assert store.active("evse-1", now_ts=now + 1800)[0] == 12.0
    assert store.active("evse-1", now_ts=now + 5000)[0] == 12.0

    comp = store.composite("evse-1", connector_id=1, duration_s=7200, now_ts=now + 10)
    periods = comp["chargingSchedule"]["chargingSchedulePeriod"]
    assert comp["connectorId"] == 1 and comp["chargingSchedule"]["chargingRateUnit"] == "A"
    assert [p["startPeriod"] for p in periods] == [0, 1790]
    # Identical consecutive limits are merged: only the 20 -> 12 transition survives.
    assert [p["limit"] for p in periods] == [20.0, 12.0]
    assert periods[0]["numberPhases"] == 3

    # Filters clear by id, purpose and finally everything.
    assert len(store.profiles("evse-1")) == 1
    assert store.clear("evse-1", profile_id=99) == []
    assert len(store.profiles("evse-1")) == 1
    assert len(store.clear("evse-1", purpose="TxDefaultProfile")) == 1
    assert store.profiles("evse-1") == []
    assert store.clear("evse-1") == []


def test_ocpp_ws_set_composite_clear_profiles_and_load_balancer_cap() -> None:
    core = ControlCoreState(db_path=":memory:")
    active = [_active_evse(f"evse-{i}") for i in range(1, 5)]
    for evse in active:
        core.evses[evse.evse_id] = evse
    cfg = GridConfig(evse_count=4)
    balancer = LoadBalancer(cfg)
    before = balancer.compute_allocations(10.0, list(core.evses.values()), AllocationMode.EQUAL)
    assert all(before.allocations[f"evse-{i}"] >= 16.0 for i in range(1, 5))

    reply = _ws(core, "evse-1", "sc-1", "SetChargingProfile", {"connectorId": 1, "csChargingProfiles": _profile(7, limit=16.0)})
    assert reply[0] == 3 and reply[1] == "sc-1" and reply[2] == {"status": "Accepted"}
    assert core.evses["evse-1"].profile_cap_a == 16.0
    capped = balancer.compute_allocations(10.0, list(core.evses.values()), AllocationMode.EQUAL)
    assert 6.0 <= capped.allocations["evse-1"] <= 16.0
    assert all(6.0 <= v <= 32.0 for v in capped.allocations.values())
    assert capped.managed_ev_load_a <= capped.headroom_a + 0.05
    assert any(log["action"] == "SetChargingProfile" and log["evse_id"] == "evse-1" for log in core.ocpp_log)
    assert any("SetChargingProfile accepted" in a.message for a in core.alerts)
    # OCPP profile cap must survive the next EVSE telemetry frame (which omits it).
    core.on_evse_telemetry("evse-1", _active_evse("evse-1", current_a=14.0).model_dump())
    assert core.evses["evse-1"].profile_cap_a == 16.0

    comp = _ws(core, "evse-1", "sc-2", "GetCompositeSchedule", {"connectorId": 1, "duration": 3600})
    assert comp[0] == 3 and comp[2]["status"] == "Accepted"
    assert comp[2]["chargingSchedule"]["chargingSchedulePeriod"][0]["limit"] == 16.0
    profiles = _ws(core, "evse-1", "sc-3", "GetChargingProfiles", {"requestId": 1})
    assert profiles[2]["status"] == "Accepted" and len(profiles[2]["chargingProfiles"]) == 1

    # Invalid profile is rejected without disturbing the active 16 A cap.
    bad = _ws(core, "evse-1", "sc-4", "SetChargingProfile", {"connectorId": 1, "csChargingProfiles": _profile(8, limit=3.0)})
    assert bad[2] == {"status": "Rejected"} and core.evses["evse-1"].profile_cap_a == 16.0

    cleared = _ws(core, "evse-1", "sc-5", "ClearChargingProfile", {"chargingProfileId": 7})
    assert cleared[2] == {"status": "Accepted"}
    assert core.evses["evse-1"].profile_cap_a is None
    restored = balancer.compute_allocations(10.0, list(core.evses.values()), AllocationMode.EQUAL)
    assert restored.allocations["evse-1"] > 16.0
    missing = _ws(core, "evse-1", "sc-6", "ClearChargingProfile", {"chargingProfileId": 7})
    assert missing[2] == {"status": "Unknown"}


def test_ocpp_zero_amp_profile_pauses_evse_and_preserves_feeder_safety() -> None:
    core = ControlCoreState(db_path=":memory:")
    for i in range(1, 5):
        core.evses[f"evse-{i}"] = _active_evse(f"evse-{i}")
    reply = _ws(core, "evse-2", "pause-1", "SetChargingProfile", {"connectorId": 1, "csChargingProfiles": _profile(11, limit=0.0)})
    assert reply[2] == {"status": "Accepted"}
    assert core.evses["evse-2"].profile_cap_a == 0.0
    balancer = LoadBalancer(GridConfig(evse_count=4))
    # Tight 70 A feeder with 55 A base -> only 14 A headroom, one EV must pause regardless.
    res = balancer.compute_allocations(55.0, list(core.evses.values()), AllocationMode.SOC_PRIORITY)
    assert res.allocations["evse-2"] == 0.0 and "evse-2" in res.paused_ids
    assert res.managed_ev_load_a <= res.headroom_a + 0.05
    assert res.managed_ev_load_a + 55.0 <= 99.0
    for evse_id, amps in res.allocations.items():
        assert amps == 0.0 or 6.0 <= amps <= 32.0, evse_id
