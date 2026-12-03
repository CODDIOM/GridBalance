"""Launches all 4 Virtual EVSE agents and the Building Feeder Meter concurrently."""

from __future__ import annotations

import asyncio
import logging

from simulators.evse_agent import VirtualEVSEAgent
from simulators.meter_agent import VirtualFeederMeter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


async def main() -> None:
    meter = VirtualFeederMeter(initial_base_load_a=45.0)
    evses = [
        VirtualEVSEAgent("evse-1", initial_connected=True, initial_soc_pct=28.0, priority=2),
        VirtualEVSEAgent("evse-2", initial_connected=True, initial_soc_pct=45.0, priority=1),
        VirtualEVSEAgent("evse-3", initial_connected=True, initial_soc_pct=62.0, priority=1),
        VirtualEVSEAgent("evse-4", initial_connected=False, initial_soc_pct=50.0, priority=1),
    ]
    await asyncio.gather(meter.run(), *(evse.run() for evse in evses))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
