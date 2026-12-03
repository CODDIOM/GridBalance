"""Real-time dynamic load-balancing engine for GridBalance-IoT."""

from __future__ import annotations

from dataclasses import dataclass

from shared.config import GRID_CONFIG, GridConfig
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry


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
    Enforces IEC 61851-1 bounds [6 A, 32 A]. If sharing I_avail across active EVs
    drops below 6 A per EV, the highest-SoC vehicle is temporarily paused so
    remaining sessions continue safely without tripping the 100 A main breaker.
    """

    def __init__(self, config: GridConfig = GRID_CONFIG) -> None:
        self.config = config

    def effective_feeder_limit(self, transformer_temp_c: float = 45.0) -> float:
        """Apply thermal derating above 65 C (1 A/C reduction, floored at 60 A)."""
        if transformer_temp_c <= 65.0:
            return self.config.feeder_limit_a
        derated = self.config.feeder_limit_a - (transformer_temp_c - 65.0)
        return round(max(60.0, derated), 1)

    def compute_allocations(
        self,
        base_load_a: float,
        evses: list[EVSETelemetry],
        mode: AllocationMode = AllocationMode.EQUAL,
        feeder_limit_override_a: float | None = None,
    ) -> AllocationResult:
        limit_a = feeder_limit_override_a if feeder_limit_override_a is not None else self.config.feeder_limit_a
        headroom_a = max(
            0.0,
            limit_a - base_load_a - self.config.safety_margin_a,
        )

        # Eligible EVs: connected, not full, not offline
        eligible = [
            e
            for e in evses
            if e.connected_vehicle
            and e.status not in (EVSEStatus.IDLE, EVSEStatus.FULL, EVSEStatus.OFFLINE)
        ]

        allocations: dict[str, float] = {e.evse_id: 0.0 for e in evses}
        paused_ids: list[str] = []

        if not eligible:
            return AllocationResult(
                headroom_a=round(headroom_a, 2),
                allocations=allocations,
                paused_ids=paused_ids,
                unmanaged_ev_load_a=0.0,
                managed_ev_load_a=0.0,
            )

        unmanaged_ev_load_a = len(eligible) * self.config.evse_max_current_a

        # Iteratively pause highest-SoC vehicle if per-EV share < 6 A IEC 61851-1 floor
        active = list(eligible)
        while active and (headroom_a / len(active)) < self.config.evse_min_current_a:
            # Pause highest-SoC vehicle (tie-break by lower priority, then id)
            victim = max(active, key=lambda e: (e.soc_pct, -e.priority, e.evse_id))
            active.remove(victim)
            paused_ids.append(victim.evse_id)
            allocations[victim.evse_id] = 0.0

        if active:
            if mode == AllocationMode.EQUAL:
                raw_share = headroom_a / len(active)
                capped = min(self.config.evse_max_current_a, raw_share)
                # Round down to 0.1 A to guarantee <= headroom_a
                safe_share = int(capped * 10) / 10.0
                for e in active:
                    allocations[e.evse_id] = safe_share
            else:
                allocations.update(self._allocate_soc_priority(active, headroom_a))

        managed_ev_load_a = round(sum(allocations.values()), 2)
        return AllocationResult(
            headroom_a=round(headroom_a, 2),
            allocations=allocations,
            paused_ids=paused_ids,
            unmanaged_ev_load_a=round(unmanaged_ev_load_a, 2),
            managed_ev_load_a=managed_ev_load_a,
        )

    def _allocate_soc_priority(
        self,
        active: list[EVSETelemetry],
        headroom_a: float,
    ) -> dict[str, float]:
        """Distribute headroom above the 6 A floor weighted by remaining SoC need & priority."""
        min_a = self.config.evse_min_current_a
        max_a = self.config.evse_max_current_a

        # Start every active charger at the 6 A floor
        result = {e.evse_id: min_a for e in active}
        remaining = max(0.0, headroom_a - min_a * len(active))

        # Iterative water-filling weighted by (100 - soc_pct + 5) * priority
        unsaturated = list(active)
        while remaining > 0.05 and unsaturated:
            weights = {
                e.evse_id: max(1.0, (105.0 - e.soc_pct) * e.priority)
                for e in unsaturated
            }
            total_weight = sum(weights.values())
            progress = 0.0
            still_unsaturated: list[EVSETelemetry] = []

            for e in unsaturated:
                extra = remaining * (weights[e.evse_id] / total_weight)
                room_to_max = max_a - result[e.evse_id]
                grant = min(extra, room_to_max)
                result[e.evse_id] += grant
                progress += grant
                if result[e.evse_id] < max_a - 1e-6:
                    still_unsaturated.append(e)

            if progress < 1e-4:
                break
            remaining -= progress
            unsaturated = still_unsaturated

        # Floor to 0.1 A so sum never exceeds headroom_a
        return {k: int(v * 10) / 10.0 for k, v in result.items()}
