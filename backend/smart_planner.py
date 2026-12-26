"""Cost-aware predictive charging planner.

Builds a 24 h / 30-min-slot schedule per EVSE that reaches the target SoC before departure at minimum
energy cost, while never exceeding the forecast per-phase headroom (feeder limit - safety margin - net base).

Safety conventions (mirrors the real-time balancer):
* per-EVSE current is 0 A or within the IEC 61851-1 range 6 A - 32 A;
* every EV is counted against the shared per-phase headroom at its full current (conservative for 1-phase);
* the planner is advisory unless explicitly applied; the real-time balancer always keeps the final say.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, cast

from backend.ml_forecaster import forecast_curve, load_model

SLOT_MIN = 30
N_SLOTS = 48
MIN_A = 6.0
MAX_A = 32.0
DEFAULT_TARIFFS = {"off_peak": 1.85, "standard": 3.20, "peak": 4.90}
CARBON_OBJECTIVES = ("cost", "carbon", "balanced")

# Representative hourly Turkish grid carbon intensity (gCO2/kWh): fossil-heavy overnight and
# evening peak, lower midday share while solar is available. Deterministic offline planning
# factor (the live telemetry endpoints use the 0.42 kg/kWh EPDK average).
_CARBON_ANCHORS = (
    (0.0, 470.0),
    (4.0, 500.0),
    (6.0, 520.0),
    (8.0, 470.0),
    (11.0, 360.0),
    (14.0, 330.0),
    (17.0, 390.0),
    (20.0, 520.0),
    (22.0, 490.0),
    (24.0, 470.0),
)


def carbon_intensity_g(hour: float) -> float:
    """Return the representative grid carbon intensity (gCO2/kWh) at a fractional hour."""
    h = float(hour) % 24.0
    for (h0, v0), (h1, v1) in zip(_CARBON_ANCHORS, _CARBON_ANCHORS[1:]):
        if h0 <= h <= h1:
            return round(v0 + (v1 - v0) * (h - h0) / (h1 - h0), 1)
    return round(_CARBON_ANCHORS[-1][1], 1)


def current_hour(core: Any) -> float:
    """Wall-clock hour: the replayed dataset hour when the demo/scenario sets one, else the system clock."""
    dataset_hour = getattr(core, "dataset_hour", None)
    if dataset_hour and ":" in str(dataset_hour):
        try:
            hh, mm = str(dataset_hour).split(":")[:2]
            return (int(hh) + int(mm) / 60.0) % 24.0
        except (TypeError, ValueError):
            pass
    now = datetime.now()
    return now.hour + now.minute / 60.0



def tariff_tier(hour: float) -> str:
    h = int(math.floor(hour)) % 24
    if h >= 22 or h < 6:
        return "off_peak"
    return "peak" if 17 <= h < 22 else "standard"


def window_minutes(window: str | None, now_hour: float) -> int | None:
    """What-if parking window. None/'asis' keeps each charger's own departure time."""
    if window in (None, "", "asis"):
        return None
    if window == "overnight":  # stay parked until 07:00
        return max(60, int(round(((7.0 - now_hour) % 24.0) * 60.0)))
    return int(float(window) * 60.0)  # hours, e.g. "12" or "24"


def _kw_per_amp(phases: int, voltage_v: float) -> float:
    if phases == 3:
        return 1.7320508075688772 * voltage_v / 1000.0
    return (voltage_v / 1.7320508075688772) / 1000.0


def _r2(x: float) -> float:
    return round(x + 0.0, 2)


def _allocate(
    evs: list[dict[str, Any]],
    headroom: list[float],
    durations: list[list[float]],
    order_key: Any,
    prices: list[float],
    voltage_v: float,
) -> dict[str, dict[str, Any]]:
    hr = headroom[:]
    out: dict[str, dict[str, Any]] = {}
    for ev_idx, ev in enumerate(evs):
        kwa = _kw_per_amp(ev["phases"], voltage_v)
        rem = ev["need_kwh"]
        amps = [0.0] * N_SLOTS
        kwh_slot = [0.0] * N_SLOTS
        slots = sorted(
            (s for s in range(N_SLOTS) if durations[ev_idx][s] > 0 and hr[s] >= MIN_A),
            key=lambda s: order_key(s, prices),
        )
        for s in slots:
            if rem <= 1e-6:
                break
            d = durations[ev_idx][s]
            need_a = rem / (kwa * d)
            cur = max(MIN_A, min(MAX_A, hr[s], need_a))
            delivered = min(rem, kwa * cur * d)
            amps[s] = cur
            kwh_slot[s] = delivered
            hr[s] -= cur
            rem -= delivered
        cost = sum(kwh_slot[s] * prices[s] for s in range(N_SLOTS))
        out[ev["evse_id"]] = {"amps": amps, "kwh": kwh_slot, "cost": cost, "shortfall": max(0.0, rem)}
    return out


def build_plan(
    evses: list[dict[str, Any]],
    now_hour: float,
    current_gross_a: float,
    feeder_limit_a: float = 100.0,
    margin_a: float = 1.0,
    tariffs: dict[str, float] | None = None,
    spot_price: float | None = None,
    voltage_v: float = 400.0,
    battery_kwh: float = 60.0,
    objective: str = "cost",
) -> dict[str, Any]:
    tariffs = tariffs or DEFAULT_TARIFFS
    objective = objective if objective in CARBON_OBJECTIVES else "cost"
    model = load_model()
    curve = forecast_curve(now_hour, current_gross_a, N_SLOTS, SLOT_MIN / 60.0, model)
    net = [max(0.0, c["gross_a"] - c["solar_a"]) for c in curve]
    headroom = [max(0.0, feeder_limit_a - margin_a - n) for n in net]
    prices = [spot_price if spot_price is not None else tariffs[tariff_tier(c["hour"])] for c in curve]
    carbons = [carbon_intensity_g(c["hour"]) for c in curve]
    if objective == "carbon":
        order_key: Any = lambda s, p: (carbons[s], s)  # noqa: E731
    elif objective == "balanced":
        p_lo, p_hi = min(prices), max(prices)
        c_lo, c_hi = min(carbons), max(carbons)
        p_span = (p_hi - p_lo) or 1.0
        c_span = (c_hi - c_lo) or 1.0
        order_key = lambda s, p: ((p[s] - p_lo) / p_span + (carbons[s] - c_lo) / c_span, s)  # noqa: E731
    else:
        order_key = lambda s, p: (p[s], s)  # noqa: E731

    if not isinstance(evses, list):
        evses = []
    active: list[dict[str, Any]] = []
    for e in evses:
        if not isinstance(e, dict) or not e.get("evse_id") or not e.get("connected_vehicle"):
            continue
        if e.get("status") == "offline":
            continue
        try:
            if not (float(e.get("soc_pct", 0.0)) < float(e.get("target_soc_pct", 100.0))):
                continue
        except (TypeError, ValueError):
            continue
        active.append(e)
    evs = []
    for e in active:
        try:
            phases = int(e.get("phases", 3))
            soc_pct = float(e.get("soc_pct", 0.0))
            target_soc_pct = float(e.get("target_soc_pct", 100.0))
            departure_minutes = int(e.get("departure_minutes", 120))
            priority = int(e.get("priority", 1))
        except (TypeError, ValueError):
            continue
        evs.append(
            {
                "evse_id": e.get("evse_id"),
                "phases": phases,
                "soc_pct": soc_pct,
                "target_soc_pct": target_soc_pct,
                "departure_minutes": departure_minutes,
                "priority": priority,
                "need_kwh": (target_soc_pct - soc_pct) / 100.0 * battery_kwh,
            }
        )
    evs.sort(key=lambda x: (cast(int, x["departure_minutes"]), -cast(int, x["priority"]), str(x["evse_id"])))
    durations = [
        [max(0.0, min(float(SLOT_MIN), cast(int, ev["departure_minutes"]) - s * SLOT_MIN)) / 60.0 for s in range(N_SLOTS)] for ev in evs
    ]

    smart = _allocate(evs, headroom, durations, order_key, prices, voltage_v)
    asap = _allocate(evs, headroom, durations, lambda s, p: (s, 0.0), prices, voltage_v)

    plans = []
    series: dict[str, list[float]] = {}
    for ev in evs:
        ev_id = str(ev["evse_id"])
        sm = smart[ev_id]
        base = asap[ev_id]
        kwh_total = sum(sm["kwh"])
        used = [s for s in range(N_SLOTS) if sm["amps"][s] > 0]
        finish_min = None
        if used:
            last = max(used)
            finish_min = int(last * SLOT_MIN + min(SLOT_MIN, int(cast(int, ev["departure_minutes"])) - last * SLOT_MIN))
        final_soc = cast(float, ev["soc_pct"]) + kwh_total / battery_kwh * 100.0
        planned_co2_g = sum(sm["kwh"][s] * carbons[s] for s in range(N_SLOTS))
        asap_co2_g = sum(base["kwh"][s] * carbons[s] for s in range(N_SLOTS))
        series[ev_id] = [_r2(a) for a in sm["amps"]]
        plans.append(
            {
                "evse_id": ev_id,
                "soc_pct": _r2(cast(float, ev["soc_pct"])),
                "target_soc_pct": _r2(cast(float, ev["target_soc_pct"])),
                "departure_minutes": int(cast(int, ev["departure_minutes"])),
                "need_kwh": _r2(cast(float, ev["need_kwh"])),
                "planned_kwh": _r2(kwh_total),
                "final_soc_pct": _r2(min(100.0, final_soc)),
                "feasible": sm["shortfall"] <= 0.01,
                "shortfall_kwh": _r2(sm["shortfall"]),
                "finish_min": finish_min,
                "now_current_a": _r2(sm["amps"][0]),
                "planned_cost_tl": _r2(sm["cost"]),
                "asap_cost_tl": _r2(base["cost"]),
                "savings_tl": _r2(base["cost"] - sm["cost"]),
                "planned_co2_g": _r2(planned_co2_g),
                "asap_co2_g": _r2(asap_co2_g),
                "co2_saved_g": _r2(asap_co2_g - planned_co2_g),
            }
        )

    total_plan = sum(p["planned_cost_tl"] for p in plans)
    total_asap = sum(p["asap_cost_tl"] for p in plans)
    total_planned_co2_g = sum(p["planned_co2_g"] for p in plans)
    total_asap_co2_g = sum(p["asap_co2_g"] for p in plans)
    total_planned_kwh = sum(p["planned_kwh"] for p in plans)
    total_amps = [_r2(sum(series[k][s] for k in series)) for s in range(N_SLOTS)]
    return {
        "model": model["model"],
        "objective": objective,
        "now_hour": _r2(now_hour % 24.0),
        "slot_minutes": SLOT_MIN,
        "slots": [
            {
                "slot": s,
                "hour": _r2(curve[s]["hour"]),
                "price_tl": _r2(prices[s]),
                "tier": "spot" if spot_price is not None else tariff_tier(curve[s]["hour"]),
                "carbon_g_per_kwh": _r2(carbons[s]),
                "gross_base_a": _r2(curve[s]["gross_a"]),
                "solar_a": _r2(curve[s]["solar_a"]),
                "net_base_a": _r2(net[s]),
                "limit_for_ev_a": _r2(max(0.0, feeder_limit_a - margin_a - net[s])),
                "planned_total_a": total_amps[s],
            }
            for s in range(N_SLOTS)
        ],
        "series_a": series,
        "evses": plans,
        "summary": {
            "planned_cost_tl": _r2(total_plan),
            "asap_cost_tl": _r2(total_asap),
            "savings_tl": _r2(total_asap - total_plan),
            "savings_pct": _r2(((total_asap - total_plan) / total_asap * 100.0) if total_asap > 0 else 0.0),
            "planned_co2_kg": _r2(total_planned_co2_g / 1000.0),
            "asap_co2_kg": _r2(total_asap_co2_g / 1000.0),
            "co2_saved_kg": _r2((total_asap_co2_g - total_planned_co2_g) / 1000.0),
            "co2_saved_pct": _r2(((total_asap_co2_g - total_planned_co2_g) / total_asap_co2_g * 100.0) if total_asap_co2_g > 0 else 0.0),
            "carbon_intensity_g_per_kwh": _r2(total_planned_co2_g / total_planned_kwh) if total_planned_kwh > 0 else 0.0,
            "objective": objective,
            "all_feasible": all(p["feasible"] for p in plans),
            "evs_planned": len(plans),
            "peak_planned_total_a": max(total_amps) if total_amps else 0.0,
        },
    }
