"""Unit tests for GridBalance-IoT LoadBalancer and OCPP 1.6 mapper."""

from backend.load_balancer import LoadBalancer
from backend.ocpp_mapper import create_evse_command
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry


def make_evse(
    evse_id: str,
    soc_pct: float = 40.0,
    status: EVSEStatus = EVSEStatus.CHARGING,
    connected: bool = True,
    priority: int = 1,
    phases: int = 3,
    assigned_phase: str = "L1",
) -> EVSETelemetry:
    return EVSETelemetry(
        evse_id=evse_id,
        status=status,
        current_a=0.0,
        power_kw=0.0,
        soc_pct=soc_pct,
        priority=priority,
        phases=phases,
        assigned_phase=assigned_phase,  # type: ignore[arg-type]
        allocated_limit_a=32.0,
        connected_vehicle=connected,
    )


def test_off_peak_night_full_32a():
    lb = LoadBalancer()
    evses = [
        make_evse("evse-1", soc_pct=25.0),
        make_evse("evse-2", soc_pct=40.0),
        make_evse("evse-3", status=EVSEStatus.IDLE, connected=False),
        make_evse("evse-4", status=EVSEStatus.IDLE, connected=False),
    ]
    res = lb.compute_allocations(base_load_a=20.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.headroom_a == 79.0
    assert res.allocations["evse-1"] == 32.0
    assert res.allocations["evse-2"] == 32.0
    assert 20.0 + res.managed_ev_load_a == 84.0


def test_daytime_peak_prevents_141a_trip():
    lb = LoadBalancer()
    evses = [make_evse(f"evse-{i}", soc_pct=30.0 + i * 10) for i in range(1, 4)]
    res = lb.compute_allocations(base_load_a=45.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.unmanaged_ev_load_a == 96.0  # 45 + 96 = 141 A trip
    assert 45.0 + res.managed_ev_load_a <= 99.0
    assert all(res.allocations[f"evse-{i}"] == 18.0 for i in range(1, 4))


def test_hvac_surge_throttles_to_13a():
    lb = LoadBalancer()
    evses = [make_evse(f"evse-{i}") for i in range(1, 4)]
    res = lb.compute_allocations(base_load_a=60.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.headroom_a == 39.0
    assert res.unmanaged_ev_load_a == 96.0  # 60 + 96 = 156 A severe fault
    assert all(res.allocations[f"evse-{i}"] == 13.0 for i in range(1, 4))
    assert 60.0 + res.managed_ev_load_a == 99.0


def test_iec_6a_floor_pauses_highest_soc():
    lb = LoadBalancer()
    evses = [
        make_evse("evse-1", soc_pct=20.0),
        make_evse("evse-2", soc_pct=45.0),
        make_evse("evse-3", soc_pct=70.0),
        make_evse("evse-4", soc_pct=88.0),
    ]
    # 80 A base -> headroom = 19 A; 19 / 4 = 4.75 A < 6 A floor -> pause evse-4 (88% SoC)
    # 19 / 3 = 6.33 A >= 6 A floor -> remaining 3 stay active
    res = lb.compute_allocations(base_load_a=80.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.paused_ids == ["evse-4"]
    assert res.allocations["evse-4"] == 0.0
    assert all(res.allocations[f"evse-{i}"] >= 6.0 for i in range(1, 4))
    assert 80.0 + res.managed_ev_load_a <= 99.0


def test_soc_priority_gives_more_to_lowest_soc():
    lb = LoadBalancer()
    evses = [
        make_evse("evse-1", soc_pct=15.0, priority=2),
        make_evse("evse-2", soc_pct=80.0, priority=1),
    ]
    res = lb.compute_allocations(base_load_a=60.0, evses=evses, mode=AllocationMode.SOC_PRIORITY)
    assert res.allocations["evse-1"] > res.allocations["evse-2"]
    assert res.allocations["evse-2"] >= 6.0
    assert 60.0 + res.managed_ev_load_a <= 99.0


def test_offline_evse_releases_allocation():
    lb = LoadBalancer()
    evses = [
        make_evse("evse-1", soc_pct=30.0, status=EVSEStatus.CHARGING),
        make_evse("evse-2", soc_pct=40.0, status=EVSEStatus.OFFLINE),
    ]
    res = lb.compute_allocations(base_load_a=60.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.allocations["evse-2"] == 0.0
    assert res.allocations["evse-1"] == 32.0


def test_ocpp_set_charging_profile_mapping():
    cmd = create_evse_command("evse-1", connector_id=1, allocated_limit_a=17.0)
    assert cmd.mode == "charge"
    assert cmd.ocpp_profile is not None
    assert cmd.ocpp_profile["action"] == "SetChargingProfile"
    period = cmd.ocpp_profile["csChargingProfiles"]["chargingSchedule"]["chargingSchedulePeriod"][0]
    assert period["limit"] == 17.0
    assert period["numberPhases"] == 3

    pause_cmd = create_evse_command("evse-4", connector_id=4, allocated_limit_a=0.0)
    assert pause_cmd.mode == "pause"
    assert pause_cmd.allocated_limit_a == 0.0


def test_phase_aware_independent_1phase_evses_get_full_32a():
    lb = LoadBalancer()
    evses = [
        make_evse("evse-1", phases=1, assigned_phase="L1"),
        make_evse("evse-2", phases=1, assigned_phase="L2"),
    ]
    # 60 A base -> 39 A headroom per phase; since L1 and L2 are independent, both get 32 A
    res = lb.compute_allocations(base_load_a=60.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.allocations["evse-1"] == 32.0
    assert res.allocations["evse-2"] == 32.0


def test_phase_aware_mixed_1phase_and_3phase_protects_l1():
    lb = LoadBalancer()
    evses = [
        make_evse("evse-1", phases=1, assigned_phase="L1"),
        make_evse("evse-2", phases=3),
    ]
    # Both share L1 (39 A headroom) -> 19.5 A each, L1 total = 60 + 39 = 99 A
    res = lb.compute_allocations(base_load_a=60.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.allocations["evse-1"] == 19.5
    assert res.allocations["evse-2"] == 19.5
    assert 60.0 + res.allocations["evse-1"] + res.allocations["evse-2"] <= 99.0
