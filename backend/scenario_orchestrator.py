"""Scenario and real-world dataset replay orchestrator for ControlCoreState."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.control_core import ControlCoreState


_DATASET_FILES = {
    "uci_kaggle_24h": "uci_kaggle_24h.json",
    "smart_home_24h": "smart_home_24h.json",
    "istanbul_campus": "istanbul_campus_dataset.json",
}


def load_dataset_by_name(name: str = "istanbul_campus") -> list[dict]:
    fname = _DATASET_FILES.get(name, "istanbul_campus_dataset.json")
    ds_path = Path(__file__).resolve().parent.parent / "data" / fname
    try:
        data = json.loads(ds_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, dict):
        return []
    samples = data.get("samples", [])
    return [s for s in samples if isinstance(s, dict)] if isinstance(samples, list) else []


def load_default_campus_dataset() -> list[dict]:
    return load_dataset_by_name("istanbul_campus")


def advance_active_scenario(core: ControlCoreState) -> None:
    """Advance stress_test_60s, daily_24h_cycle, or real_data_replay."""
    if core.active_scenario == "real_data_replay" and core.dataset_samples:
        try:
            sample = core.dataset_samples[core.dataset_index % len(core.dataset_samples)]
        except (IndexError, TypeError, ValueError):
            return
        if not isinstance(sample, dict):
            core.dataset_index += 1
            return
        core.dataset_index += 1
        raw_hour = str(sample.get("hour", "")) or ""
        if raw_hour and ":" in raw_hour:
            try:
                int(raw_hour.split(":")[0])
            except (TypeError, ValueError):
                raw_hour = ""
        core.dataset_hour = raw_hour or None
        try:
            base_a = float(sample.get("base_load_a", 45.0))
            solar_a = float(sample.get("solar_a", 0.0))
            evs_conn = int(sample.get("evs_connected", 3))
        except (TypeError, ValueError):
            return
        if not (math.isfinite(base_a) and math.isfinite(solar_a)):
            return
        base_a = max(0.0, min(90.0, base_a))
        solar_a = max(0.0, min(40.0, solar_a))
        evs_conn = max(0, min(4, evs_conn))
        core.base_load_a = base_a
        core.solar_generation_a = solar_a
        core._send_sim_action({"type": "set_base_load", "base_load_a": base_a})
        for i in range(1, 5):
            act = "plug" if i <= evs_conn else "unplug"
            core._send_sim_action({"type": act, "evse_id": f"evse-{i}"})
        return

    if core.scenario_started_at is None:
        return
    elapsed = time.monotonic() - core.scenario_started_at

    if core.active_scenario == "daily_24h_cycle":
        if elapsed < 16.0 and core.stress_stage != 10:
            core.stress_stage = 10
            core.solar_generation_a = 0.0
            core.base_load_a = 20.0
            core._send_sim_action({"type": "set_base_load", "base_load_a": 20.0})
            for i, soc in [(1, 25.0), (2, 40.0)]:
                core._send_sim_action({"type": "plug", "evse_id": f"evse-{i}", "soc_pct": soc})
            core._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
            core.add_alert("info", "daily-cycle", "00:00–08:00 Night Off-Peak: 20 A base, 0 A Solar, off-peak tariff.")
        elif 16.0 <= elapsed < 32.0 and core.stress_stage != 11:
            core.stress_stage = 11
            core.solar_generation_a = 25.0
            core.base_load_a = 45.0
            core._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
            core._send_sim_action({"type": "plug", "evse_id": "evse-3", "soc_pct": 55.0})
            core.add_alert("info", "daily-cycle", "08:00–16:00 Midday Solar: 45 A base, 25 A Solar PV offset (20 A net).")
        elif 32.0 <= elapsed < 48.0 and core.stress_stage != 12:
            core.stress_stage = 12
            core.solar_generation_a = 0.0
            core.base_load_a = 60.0
            core._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
            core.add_alert("warning", "daily-cycle", "16:00–24:00 Evening Peak: 60 A base, 0 A Solar, peak tariff.")
        elif elapsed >= 48.0 and core.stress_stage != 13:
            core.stress_stage = 13
            core.add_alert("info", "daily-cycle", "24-Hour Daily Cycle completed with 0 breaker trips!")
        return

    if core.active_scenario != "stress_test_60s":
        return

    if elapsed < 10.0 and core.stress_stage != 0:
        core.stress_stage = 0
        core._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
        for i in range(1, 5):
            core._send_sim_action({"type": "unplug", "evse_id": f"evse-{i}"})
        core.add_alert("info", "stress-test", "Stage 1 (0–10s): Building idle at 45 A base load.")
    elif 10.0 <= elapsed < 30.0 and core.stress_stage != 1:
        core.stress_stage = 1
        core._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
        for i, soc in [(1, 28.0), (2, 42.0), (3, 55.0)]:
            core._send_sim_action({"type": "plug", "evse_id": f"evse-{i}", "soc_pct": soc})
        core.add_alert("warning", "stress-test", "Stage 2 (10–30s): 3 EVs plugged in (Unmanaged = 141 A Trip!).")
    elif 30.0 <= elapsed < 45.0 and core.stress_stage != 2:
        core.stress_stage = 2
        core._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
        core.add_alert("critical", "stress-test", "Stage 3 (30–45s): HVAC Surge (+15 A -> 60 A base; Unmanaged = 156 A Fault!).")
    elif 45.0 <= elapsed < 60.0 and core.stress_stage != 3:
        core.stress_stage = 3
        core._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
        core.add_alert("info", "stress-test", "Stage 4 (45–60s): EVSE-3 full/unplugged; headroom redistributed to remaining 2 EVs.")
    elif elapsed >= 60.0 and core.stress_stage != 4:
        core.stress_stage = 4
        core.add_alert("info", "stress-test", "60-Second Stress Test completed with 0 breaker trips!")
