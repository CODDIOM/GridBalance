"""Real-time phase-aware dynamic load-balancing engine for GridBalance-IoT."""

from __future__ import annotations

from dataclasses import dataclass

from shared.config import GRID_CONFIG, GridConfig
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry

PHASES: tuple[str, ...] = ("L1", "L2", "L3")


def evse_phases(evse: EVSETelemetry) -> tuple[str, ...]:
    """Return the electrical phases drawn by an EVSE (all 3 for 3-phase, assigned_phase for 1-phase)."""
    if evse.phases == 3:
        return PHASES
    return (evse.assigned_phase,)


@dataclass
class AllocationResult:
    headroom_a: float
    allocations: dict[str, float]
    paused_ids: list[str]
    unmanaged_ev_load_a: float
    managed_ev_load_a: float


class LoadBalancer:
    """Computes safe per-EVSE current limits every control cycle (2s).

    Formula:
        I_avail = max(0, I_max - I_base - I_margin)
    Enforces IEC 61851-1 bounds [6 A, 32 A] per phase (L1/L2/L3). If sharing
    I_avail across active EVs on any phase drops below 6 A per EV, the
    highest-SoC vehicle on that phase is temporarily paused so remaining
    sessions continue safely without tripping the 100 A main breaker.
    """

    def __init__(self, config: GridConfig = GRID_CONFIG) -> None:
        self.config = config

    def effective_feeder_limit(
        self, transformer_temp_c: float = 45.0, voltage_v: float = 400.0
    ) -> float:
        """Apply thermal derating above 65 C and under-voltage sag derating below 380 V."""
        import math
        try:
            limit = float(self.config.feeder_limit_a)
            temp = float(transformer_temp_c)
            volt = float(voltage_v)
        except (TypeError, ValueError):
            return round(float(self.config.feeder_limit_a), 1)
        if not all(math.isfinite(v) for v in (limit, temp, volt)):
            return round(float(self.config.feeder_limit_a), 1)
        # Never let the derating floor push a small-site feeder above its configured rating.
        floor = min(60.0, limit)
        if temp > 65.0:
            limit = max(floor, limit - (temp - 65.0))
        if volt < 380.0:
            sag_factor = max(0.75, volt / 400.0)
            limit = max(floor, limit * sag_factor)
        return round(limit, 1)

    def compute_allocations(
        self,
        base_load_a: float,
        evses: list[EVSETelemetry],
        mode: AllocationMode = AllocationMode.EQUAL,
        feeder_limit_override_a: float | None = None,
    ) -> AllocationResult:
        if feeder_limit_override_a is None:
            try:
                limit_a = float(self.config.feeder_limit_a)
            except (TypeError, ValueError):
                limit_a = 100.0
        else:
            try:
                limit_a = float(feeder_limit_override_a)
            except (TypeError, ValueError):
                limit_a = float(self.config.feeder_limit_a)
        try:
            base_load_a = float(base_load_a)
        except (TypeError, ValueError):
            base_load_a = 0.0
        try:
            margin = float(self.config.safety_margin_a)
        except (TypeError, ValueError):
            margin = 1.0
        headroom_a = max(
            0.0,
            limit_a - base_load_a - margin,
        )

        # Eligible EVs: connected, not full, not offline, not discharging V2G, not paused by OCPP profile
        profile_paused = [
            e.evse_id for e in evses if e.connected_vehicle and e.profile_cap_a is not None and e.profile_cap_a <= 0.0
        ]
        eligible = [
            e
            for e in evses
            if e.connected_vehicle
            and not (e.v2g_enabled and e.v2g_discharge_a > 0.0)
            and not (e.profile_cap_a is not None and e.profile_cap_a <= 0.0)
            and e.status not in (EVSEStatus.IDLE, EVSEStatus.FULL, EVSEStatus.OFFLINE)
        ]

        allocations: dict[str, float] = {e.evse_id: 0.0 for e in evses}
        paused_ids: list[str] = list(profile_paused)

        if not eligible:
            return AllocationResult(
                headroom_a=round(headroom_a, 2),
                allocations=allocations,
                paused_ids=paused_ids,
                unmanaged_ev_load_a=0.0,
                managed_ev_load_a=0.0,
            )

        unmanaged_ev_load_a = len(eligible) * self.config.evse_max_current_a
        min_a = self.config.evse_min_current_a

        # Iteratively pause highest-SoC vehicle on any overloaded phase to honor 6 A IEC floor
        active = list(eligible)
        while active:
            overloaded_phase = next(
                (
                    p
                    for p in PHASES
                    if sum(min_a for e in active if p in evse_phases(e)) > headroom_a + 1e-6
                ),
                None,
            )
            if overloaded_phase is None:
                break
            on_phase = [e for e in active if overloaded_phase in evse_phases(e)]
            victim = max(on_phase, key=lambda e: (e.soc_pct, -e.priority, e.evse_id))
            active.remove(victim)
            paused_ids.append(victim.evse_id)
            allocations[victim.evse_id] = 0.0

        if active:
            allocations.update(self._allocate_phase_aware(active, headroom_a, mode))

        managed_ev_load_a = round(sum(allocations.values()), 2)
        return AllocationResult(
            headroom_a=round(headroom_a, 2),
            allocations=allocations,
            paused_ids=paused_ids,
            unmanaged_ev_load_a=round(unmanaged_ev_load_a, 2),
            managed_ev_load_a=managed_ev_load_a,
        )

    def _allocate_phase_aware(
        self,
        active: list[EVSETelemetry],
        headroom_a: float,
        mode: AllocationMode,
    ) -> dict[str, float]:
        """Distribute per-phase headroom above the 6 A floor via phase-safe water-filling."""
        min_a = self.config.evse_min_current_a
        max_a = self.config.evse_max_current_a

        result = {e.evse_id: min_a for e in active}
        rem = {
            p: max(0.0, headroom_a - sum(result[e.evse_id] for e in active if p in evse_phases(e)))
            for p in PHASES
        }

        from shared.config import bms_taper_cap_a

        caps = {
            e.evse_id: min(
                max_a,
                bms_taper_cap_a(e.soc_pct),
                max(min_a, float(e.manual_cap_a)) if e.manual_cap_a is not None else max_a,
                max(min_a, float(e.profile_cap_a)) if e.profile_cap_a is not None else max_a,
            )
            for e in active
        }

        while True:
            unsaturated = [
                e
                for e in active
                if result[e.evse_id] < caps[e.evse_id] - 1e-6
                and min(rem[p] for p in evse_phases(e)) > 0.05
            ]
            if not unsaturated:
                break

            weights = {
                e.evse_id: (
                    1.0
                    if mode == AllocationMode.EQUAL
                    else self._soc_urgency_weight(e)
                )
                for e in unsaturated
            }
            phase_weights = {
                p: sum(weights[e.evse_id] for e in unsaturated if p in evse_phases(e))
                for p in PHASES
            }

            rem_snapshot = dict(rem)
            progress = 0.0
            for e in unsaturated:
                phases = evse_phases(e)
                step_rate = min(rem_snapshot[p] / phase_weights[p] for p in phases)
                grant = min(weights[e.evse_id] * step_rate, caps[e.evse_id] - result[e.evse_id])
                if grant > 0.0:
                    result[e.evse_id] += grant
                    for p in phases:
                        rem[p] = max(0.0, rem[p] - grant)
                    progress += grant

            if progress < 1e-4:
                break

        # Floor to 0.1 A so per-phase sum never exceeds headroom_a
        return {k: int(v * 10) / 10.0 for k, v in result.items()}

    @staticmethod
    def _soc_urgency_weight(e: EVSETelemetry) -> float:
        """Combine SoC deficit, operator priority, and departure-time urgency."""
        needed_soc = max(5.0, e.target_soc_pct - e.soc_pct)
        urgency = (needed_soc / max(15, e.departure_minutes)) * 60.0
        return max(1.0, (105.0 - e.soc_pct) * e.priority * (1.0 + urgency * 0.25))
