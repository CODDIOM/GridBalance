"""Hardware-free scale and fault-injection harness for the phase-aware LoadBalancer.

The harness builds large synthetic EVSE fleets, drives a deterministic series of load
cycles with injected EVSE dropouts, base-load surges and thermal/voltage derating, and
checks the safety envelope on every phase after every cycle. It is reused by
``scripts/scale_benchmark.py`` and by the regression tests.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import asdict, dataclass
from typing import Literal

from backend.load_balancer import LoadBalancer, evse_phases
from shared.config import GRID_CONFIG
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry

PHASES: tuple[Literal["L1", "L2", "L3"], ...] = ("L1", "L2", "L3")
DEFAULT_SIZES = (100, 500, 1000)
_TOLERANCE_A = 0.05
_DERATE_TEMP_C = 78.0
_DERATE_VOLTAGE_V = 382.0


@dataclass
class ScaleResult:
    """Outcome of one deterministic scale/fault-injection run."""

    evse_count: int
    cycles: int
    mode: str
    seed: int
    p50_latency_ms: float
    p95_latency_ms: float
    max_latency_ms: float
    max_phase_total_a: float
    over_limit_violations: int
    bounds_violations: int
    total_allocations: int
    paused_allocations: int
    fault_events: int
    derating_events: int

    def as_dict(self) -> dict:
        return asdict(self)


def _percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(math.ceil(ratio * len(ordered))) - 1))
    return ordered[index]


def build_fleet(evse_count: int, seed: int = 42) -> list[EVSETelemetry]:
    """Create a mixed 1-phase / 3-phase fleet with deterministic SoC and departure spread."""
    rng = random.Random(seed)
    fleet: list[EVSETelemetry] = []
    for index in range(evse_count):
        phase = PHASES[index % len(PHASES)]
        soc = round(rng.uniform(5.0, 98.0), 1)
        phases = 1 if rng.random() < 0.3 else 3
        connected = rng.random() < 0.9
        fleet.append(
            EVSETelemetry(
                evse_id=f"evse-{index + 1}",
                status=EVSEStatus.CHARGING if connected else EVSEStatus.IDLE,
                current_a=0.0,
                power_kw=0.0,
                soc_pct=soc,
                target_soc_pct=round(min(100.0, max(soc + 5.0, rng.choice([80.0, 85.0, 90.0, 95.0]))), 1),
                departure_minutes=rng.randint(30, 480),
                priority=rng.randint(1, 3),
                phases=phases,
                assigned_phase=phase,
                connected_vehicle=connected,
                allocated_limit_a=min(32.0, round(rng.uniform(0.0, 32.0), 1)),
            )
        )
    return fleet


def _restore_online(fleet: list[EVSETelemetry], rng: random.Random) -> None:
    for evse in fleet:
        if rng.random() < 0.25:
            evse.status = EVSEStatus.CHARGING
            evse.connected_vehicle = True


def _inject_faults(fleet: list[EVSETelemetry], rng: random.Random) -> int:
    """Mark a small share of the fleet offline and disconnect some vehicles for this cycle."""
    changed = 0
    for evse in fleet:
        if rng.random() < 0.05:
            offline = rng.random() < 0.6
            evse.status = EVSEStatus.OFFLINE if offline else EVSEStatus.IDLE
            evse.connected_vehicle = not offline and rng.random() < 0.5
            changed += 1
    return changed


def run_scale_case(
    evse_count: int = 100,
    cycles: int = 40,
    mode: AllocationMode = AllocationMode.EQUAL,
    seed: int = 42,
    inject_faults: bool = True,
) -> ScaleResult:
    """Run one scale case and verify the per-phase safety envelope every cycle."""
    lb = LoadBalancer(GRID_CONFIG)
    fleet = build_fleet(evse_count, seed)
    limit_a = float(GRID_CONFIG.feeder_limit_a)
    margin_a = float(GRID_CONFIG.safety_margin_a)
    min_a = float(GRID_CONFIG.evse_min_current_a)
    max_a = float(GRID_CONFIG.evse_max_current_a)

    latencies: list[float] = []
    max_phase_total = 0.0
    over_limit = 0
    bounds_violations = 0
    total_allocations = 0
    paused_allocations = 0
    fault_events = 0
    derating_events = 0

    for cycle in range(cycles):
        rng = random.Random(seed * 10_000 + cycle)
        wave = 25.0 + 55.0 * (0.5 + 0.5 * math.sin(cycle / 4.0))
        base_load = round(max(0.0, min(96.0, wave + rng.uniform(-6.0, 12.0))), 2)
        if inject_faults and cycle % 17 == 16:
            base_load = 94.0
        effective_limit = limit_a
        if inject_faults and cycle % 13 == 12:
            effective_limit = lb.effective_feeder_limit(transformer_temp_c=_DERATE_TEMP_C, voltage_v=_DERATE_VOLTAGE_V)
            derating_events += 1
        if inject_faults:
            if cycle % 11 == 5:
                fault_events += _inject_faults(fleet, rng)
            elif cycle % 23 == 22:
                _restore_online(fleet, rng)

        started = time.perf_counter()
        result = lb.compute_allocations(
            base_load_a=base_load,
            evses=fleet,
            mode=mode,
            feeder_limit_override_a=effective_limit,
        )
        latencies.append((time.perf_counter() - started) * 1000.0)

        for evse in fleet:
            allocated = float(result.allocations.get(evse.evse_id, 0.0))
            evse.allocated_limit_a = min(max_a, max(0.0, allocated))
            total_allocations += 1
            if allocated == 0.0:
                paused_allocations += 1
                continue
            if not (min_a - _TOLERANCE_A <= allocated <= max_a + _TOLERANCE_A):
                bounds_violations += 1
            if not evse.connected_vehicle or evse.status in (EVSEStatus.IDLE, EVSEStatus.FULL, EVSEStatus.OFFLINE):
                bounds_violations += 1

        headroom = max(0.0, effective_limit - base_load - margin_a)
        for phase in PHASES:
            phase_ev_a = sum(
                float(result.allocations.get(evse.evse_id, 0.0))
                for evse in fleet
                if phase in evse_phases(evse)
            )
            if phase_ev_a > headroom + _TOLERANCE_A:
                over_limit += 1
            max_phase_total = max(max_phase_total, base_load + phase_ev_a)

    return ScaleResult(
        evse_count=evse_count,
        cycles=cycles,
        mode=mode.value,
        seed=seed,
        p50_latency_ms=round(_percentile(latencies, 0.50), 4),
        p95_latency_ms=round(_percentile(latencies, 0.95), 4),
        max_latency_ms=round(max(latencies, default=0.0), 4),
        max_phase_total_a=round(max_phase_total, 2),
        over_limit_violations=over_limit,
        bounds_violations=bounds_violations,
        total_allocations=total_allocations,
        paused_allocations=paused_allocations,
        fault_events=fault_events,
        derating_events=derating_events,
    )
