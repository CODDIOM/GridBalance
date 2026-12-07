"""Ingest the 3 downloaded Kaggle datasets into compact 24h 400V 3-phase profiles.

Sources:
  1. uciml/electric-power-consumption-data-set (household_power_consumption.txt)
  2. anikannal/solar-power-generation-data (Plant_1_Generation_Data.csv)
  3. taranvee/smart-home-dataset-with-weather-information (HomeC.csv)
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_ROOT = Path.home() / ".cache" / "kagglehub" / "datasets"
SQRT3_400V_KV = math.sqrt(3.0) * 0.4


def _kw_to_3p_amps(kw: float) -> float:
    return round(kw / SQRT3_400V_KV, 1)


def _resolve_dataset_dir(slug: str) -> Path:
    ver_dir = CACHE_ROOT / slug / "versions"
    if ver_dir.exists():
        versions = sorted(ver_dir.iterdir(), key=lambda p: p.name, reverse=True)
        if versions:
            return versions[0]
    import kagglehub  # type: ignore[import-not-found]

    return Path(kagglehub.dataset_download(slug))


def _aggregate_uci_hourly(txt_path: Path) -> dict[int, float]:
    sums: dict[int, float] = defaultdict(float)
    counts: dict[int, int] = defaultdict(int)
    with txt_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            val = row.get("Global_active_power", "")
            t = row.get("Time", "")
            if not val or val == "?" or len(t) < 2:
                continue
            try:
                hr = int(t[:2])
                kw = float(val)
            except ValueError:
                continue
            sums[hr] += kw
            counts[hr] += 1
    return {h: (sums[h] / counts[h]) for h in range(24) if counts[h] > 0}


def _aggregate_solar_plant_hourly(csv_path: Path) -> dict[int, float]:
    sums: dict[int, float] = defaultdict(float)
    counts: dict[int, int] = defaultdict(int)
    with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dt = row.get("DATE_TIME", "")
            ac_raw = row.get("AC_POWER", "")
            if len(dt) < 13 or not ac_raw:
                continue
            try:
                hr = int(dt[11:13])
                ac = float(ac_raw)
            except ValueError:
                continue
            sums[hr] += ac
            counts[hr] += 1
    # Normalize peak inverter output to a 20 kW campus rooftop array
    raw_means = {h: (sums[h] / counts[h] if counts[h] else 0.0) for h in range(24)}
    peak = max(raw_means.values()) or 1.0
    return {h: round((raw_means[h] / peak) * 20.0, 2) for h in range(24)}


def _aggregate_smart_home_hourly(csv_path: Path) -> tuple[dict[int, float], dict[int, float]]:
    use_sums: dict[int, float] = defaultdict(float)
    sol_sums: dict[int, float] = defaultdict(float)
    counts: dict[int, int] = defaultdict(int)
    with csv_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            use_raw = row.get("use [kW]", "")
            sol_raw = row.get("Solar [kW]", "")
            if not use_raw:
                continue
            try:
                hr = (idx // 60) % 24
                use_kw = float(use_raw)
                sol_kw = max(0.0, float(sol_raw) - 0.004) if sol_raw else 0.0
            except ValueError:
                continue
            use_sums[hr] += use_kw
            sol_sums[hr] += sol_kw
            counts[hr] += 1
    use_avg = {h: (use_sums[h] / counts[h] if counts[h] else 1.0) for h in range(24)}
    sol_avg = {h: (sol_sums[h] / counts[h] if counts[h] else 0.0) for h in range(24)}
    return use_avg, sol_avg


def main() -> None:
    uci_dir = _resolve_dataset_dir("uciml/electric-power-consumption-data-set")
    solar_dir = _resolve_dataset_dir("anikannal/solar-power-generation-data")
    home_dir = _resolve_dataset_dir("taranvee/smart-home-dataset-with-weather-information")

    uci_kw = _aggregate_uci_hourly(uci_dir / "household_power_consumption.txt")
    solar_kw = _aggregate_solar_plant_hourly(solar_dir / "Plant_1_Generation_Data.csv")
    home_use_kw, home_sol_kw = _aggregate_smart_home_hourly(home_dir / "HomeC.csv")

    # Scale 25-unit commercial/residential feeder cluster to 100 A 400V 3-phase service
    # uci_kaggle_24h keeps 12 x 2-hour intervals for backward API compatibility; smart_home_24h uses 24 x 1-hour intervals
    uci_samples = []
    home_samples = []
    csv_lines = ["timestamp;Global_active_power;AC_POWER;evs_connected"]
    for h in range(24):
        cluster_kw = round(uci_kw[h] * 25.0, 2)
        pv_kw = solar_kw[h]
        evs = 4 if 9 <= h <= 17 else (3 if 7 <= h <= 21 else 2)
        if h % 2 == 0:
            uci_samples.append(
                {
                    "hour": f"{h:02d}:00",
                    "kw": cluster_kw,
                    "base_load_a": _kw_to_3p_amps(cluster_kw),
                    "solar_a": _kw_to_3p_amps(pv_kw),
                    "evs_connected": evs,
                }
            )
        csv_lines.append(f"2026-05-01 {h:02d}:00;{cluster_kw};{pv_kw};{evs}")

        sh_kw = round(home_use_kw[h] * 35.0, 2)
        sh_pv_kw = round(home_sol_kw[h] * 60.0, 2)
        home_samples.append(
            {
                "hour": f"{h:02d}:00",
                "kw": sh_kw,
                "base_load_a": _kw_to_3p_amps(sh_kw),
                "solar_a": _kw_to_3p_amps(sh_pv_kw),
                "evs_connected": evs,
            }
        )

    (DATA_DIR / "uci_kaggle_24h.json").write_text(
        json.dumps(
            {
                "dataset_id": "uci_kaggle_24h",
                "site_name": "UCI / Kaggle Electric Power + Solar Plant 1 (24h Real Aggregate)",
                "source": "uciml/electric-power-consumption-data-set + anikannal/solar-power-generation-data",
                "co2_factor_kg_per_kwh": 0.42,
                "samples": uci_samples,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (DATA_DIR / "smart_home_24h.json").write_text(
        json.dumps(
            {
                "dataset_id": "smart_home_24h",
                "site_name": "Kaggle Smart Home + Weather PV Cluster (24h Real Aggregate)",
                "source": "taranvee/smart-home-dataset-with-weather-information",
                "co2_factor_kg_per_kwh": 0.42,
                "samples": home_samples,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (DATA_DIR / "sample_kaggle_smart_meter.csv").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")
    print("Ingested 3 Kaggle datasets -> uci_kaggle_24h.json, smart_home_24h.json, sample_kaggle_smart_meter.csv")


if __name__ == "__main__":
    main()
