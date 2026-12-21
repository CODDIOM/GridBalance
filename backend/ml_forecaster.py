"""Base-load forecaster backed by the offline-trained ridge/Fourier model (data/ml_baseload_model.json)."""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent.parent / "data" / "ml_baseload_model.json"


@lru_cache(maxsize=1)
def load_model() -> dict:
    return json.loads(MODEL_PATH.read_text(encoding="utf-8"))


def _features(hour: float, harmonics: int) -> list[float]:
    feats = [1.0]
    for k in range(1, harmonics + 1):
        ang = 2.0 * math.pi * k * hour / 24.0
        feats += [math.sin(ang), math.cos(ang)]
    return feats


def predict_gross_a(hour: float, model: dict | None = None) -> float:
    """Gross building base load (A, per phase) predicted for a wall-clock hour (0-24)."""
    m = model or load_model()
    h = hour % 24.0
    return max(0.0, sum(w * f for w, f in zip(m["weights"], _features(h, m["harmonics"]), strict=False)))


def solar_a(hour: float, model: dict | None = None) -> float:
    """Typical PV generation (A) at an hour, linearly interpolated from the 24-value profile."""
    m = model or load_model()
    prof = m["solar_profile_a"]
    h = hour % 24.0
    i0 = int(math.floor(h)) % 24
    frac = h - math.floor(h)
    return prof[i0] + (prof[(i0 + 1) % 24] - prof[i0]) * frac


def forecast_curve(
    now_hour: float,
    current_gross_a: float,
    n_slots: int = 48,
    slot_h: float = 0.5,
    model: dict | None = None,
) -> list[dict]:
    """Hybrid forecast: ridge prediction + live offset that decays with horizon (tau_h)."""
    m = model or load_model()
    offset = current_gross_a - predict_gross_a(now_hour, m)
    curve = []
    for s in range(n_slots):
        t_h = s * slot_h
        hour = (now_hour + t_h) % 24.0
        gross = max(0.0, predict_gross_a(hour, m) + offset * math.exp(-t_h / m["tau_h"]))
        curve.append({"slot": s, "hour": hour, "gross_a": gross, "solar_a": solar_a(hour, m)})
    return curve
