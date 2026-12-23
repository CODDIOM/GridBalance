"""Run the AI Ops Agent through one simulated day and report what it learned.

The control core runs in memory, so nothing touches the real database or the broker. Four chargers
serve twelve vehicles over 24 hours; the base load follows a daily profile with an evening peak.
In ``auto`` mode the agent executes its own top recommendation, and every execution is recorded in
the outcome memory that calibrates confidence.

Usage::

    uv run python scripts/simulate_agent_day.py [--seed 7]

The script prints the safety envelope, the applied actions, and the learning table. It exits with
code ``1`` if the feeder limit (``<= 99 A``) was ever exceeded.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.control_core import ControlCoreState  # noqa: E402
from shared.config import GRID_CONFIG, three_phase_kw  # noqa: E402
from shared.models import EVSEStatus  # noqa: E402

STEP_MINUTES = 5
STEPS = 24 * 60 // STEP_MINUTES
APPLY_COOLDOWN_STEPS = 6  # at most one action per 30 simulated minutes
MAX_ACTIONS_PER_STEP = 1
BATTERY_KWH = float(GRID_CONFIG.default_battery_kwh)


def base_load_profile(hour: float) -> float:
    """Daily feeder base load in amps: quiet night, midday work, evening peak.

    Short spikes every two hours stand in for the building's own loads (kitchen, HVAC, lifts), so
    congestion returns several times a day and the agent has more than one event to learn from.
    """
    if hour < 6.0:
        base = 38.0
    elif hour < 9.0:
        base = 55.0
    elif hour < 12.0:
        base = 62.0
    elif hour < 17.0:
        base = 70.0
    elif hour < 21.0:
        base = 88.0
    else:
        base = 50.0
    cycle = hour % 2.0
    if cycle < 0.5:
        base += 18.0
    return base


def arrival_hours(rng: random.Random, count: int) -> list[float]:
    """Spread twelve vehicle arrivals across the day, with a busy evening."""
    windows = [(7.0, 9.0), (9.0, 12.0), (12.0, 17.0), (17.0, 21.0), (21.0, 23.0)]
    arrivals = [rng.uniform(*windows[i % len(windows)]) for i in range(count)]
    return sorted(arrivals)


def spawn(core: ControlCoreState, evse_id: str, rng: random.Random) -> None:
    evse = core.evses[evse_id]
    evse.connected_vehicle = True
    evse.status = EVSEStatus.CHARGING
    evse.soc_pct = round(rng.uniform(25.0, 55.0), 1)
    evse.target_soc_pct = 85.0
    evse.current_a = 0.0


def advance_soc(evse: Any, allocation_a: float, minutes: int) -> None:
    """Advance the state of charge like the virtual edge does (10x demo scaling)."""
    if not getattr(evse, "connected_vehicle", False):
        return
    current = max(GRID_CONFIG.evse_min_current_a, min(GRID_CONFIG.evse_max_current_a, allocation_a))
    kwh = three_phase_kw(current) * (minutes / 60.0)
    evse.soc_pct = min(100.0, round(evse.soc_pct + (kwh / BATTERY_KWH) * 100.0 * 10.0, 2))


def success_rate(entry: dict) -> float:
    samples = int(entry.get("samples", 0) or 0)
    successes = int(entry.get("successes", 0) or 0)
    return (successes / samples * 100.0) if samples else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description="24-hour AI Ops Agent simulation")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    core = ControlCoreState(db_path=":memory:")
    # The loop below plays the operator: it presses Apply on the top recommendation. Auto mode is
    # not used because its repeat cooldown is wall-clock (5 min of real time), and this script
    # compresses 24 h into a few seconds.
    core.ai_agent.set_mode("shadow")
    evse_ids = [f"evse-{i}" for i in range(1, GRID_CONFIG.evse_count + 1)]
    arrivals = arrival_hours(rng, 12)

    pending = list(arrivals)
    busy: dict[str, float] = {}
    sessions_done = 0
    applied = 0
    last_apply_step = -APPLY_COOLDOWN_STEPS
    max_feeder_a = 0.0
    violations = 0
    shifts: dict[str, float] = {}
    samples_seen: dict[str, int] = {}

    for step in range(STEPS):
        hour = (step * STEP_MINUTES) / 60.0
        core.base_load_a = base_load_profile(hour)
        core.transformer_temp_c = round(min(95.0, 35.0 + core.base_load_a * 0.18), 1)

        # A vehicle leaves when it reaches its target or its session is long enough.
        for evse_id, started in list(busy.items()):
            evse = core.evses[evse_id]
            if evse.soc_pct >= evse.target_soc_pct or hour - started > 3.5:
                evse.connected_vehicle = False
                evse.status = EVSEStatus.IDLE
                evse.current_a = 0.0
                del busy[evse_id]
                sessions_done += 1

        # A waiting vehicle takes the first free charger.
        while pending and pending[0] <= hour:
            free = [e for e in evse_ids if e not in busy]
            if not free:
                break
            evse_id = free[0]
            spawn(core, evse_id, rng)
            busy[evse_id] = hour
            pending.pop(0)

        for evse_id in evse_ids:
            core.last_seen[evse_id] = time.monotonic()
        core.run_control_cycle()

        allocations = dict(core._last_allocations)
        for evse_id in busy:
            advance_soc(core.evses[evse_id], allocations.get(evse_id, 0.0), STEP_MINUTES)

        insights = core.ai_agent.assess(core)
        for insight in insights:
            memory = insight.get("memory") or {}
            if memory.get("samples"):
                base = float(insight.get("base_confidence", insight["confidence"]))
                shifts[insight["id"]] = round(insight["confidence"] - base, 3)
                samples_seen[insight["id"]] = int(memory["samples"])
        feeder_a = round(
            core.base_load_a - core.solar_generation_a - core.bess_discharge_a + sum(allocations.values()), 2
        )
        max_feeder_a = max(max_feeder_a, feeder_a)
        if feeder_a > GRID_CONFIG.feeder_limit_a - GRID_CONFIG.safety_margin_a + 0.001:
            violations += 1

        if step - last_apply_step >= APPLY_COOLDOWN_STEPS:
            actionable = [
                i for i in insights if i.get("action") and i.get("severity") in ("high", "critical", "warning")
            ]
            for insight in actionable[:MAX_ACTIONS_PER_STEP]:
                result = core.ai_agent.apply(core, insight["id"])
                if result.get("applied"):
                    applied += 1
                    last_apply_step = step
                break

        if args.verbose and step % 24 == 0:
            print(f"{hour:5.1f}h  base {core.base_load_a:5.1f} A  feeder {feeder_a:6.1f} A  actions {applied}")

    stats = core.db.agent_outcome_stats()
    print(f"seed {args.seed}: {STEPS} steps of {STEP_MINUTES} min")
    print(f"vehicles served : {sessions_done} of 12   actions applied: {applied}")
    print(f"peak feeder     : {max_feeder_a:.1f} A (limit {GRID_CONFIG.feeder_limit_a - GRID_CONFIG.safety_margin_a:.1f} A)")
    print(f"violations      : {violations}")
    print("learning:")
    if not stats:
        print("  no outcome was recorded")
    for rule_id, entry in sorted(stats.items()):
        print(
            f"  {rule_id:<22} n={entry.get('samples', 0):<3} "
            f"success={success_rate(entry):.0f}% "
            f"avg headroom gain={float(entry.get('avg_headroom_gain_a', 0.0)):+.1f} A"
        )
    print("confidence shift caused by the outcome memory:")
    if not shifts:
        print("  no rule had enough outcomes to move")
    for rule_id in sorted(shifts):
        print(f"  {rule_id:<22} n={samples_seen[rule_id]:<3} shift={shifts[rule_id]:+.3f}")

    core.db.close()
    return 0 if violations == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
