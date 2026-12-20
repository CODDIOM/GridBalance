"""Lightweight rolling base-load and EV headroom forecaster."""

from __future__ import annotations

import math
from collections import deque


class LoadForecaster:
    """Predicts +5m and +15m building base load using bounded moving-average + trend."""

    def __init__(self, window_size: int = 30) -> None:
        self._samples: deque[float] = deque(maxlen=window_size)

    def record(self, net_base_load_a: float) -> None:
        try:
            value = float(net_base_load_a)
        except (TypeError, ValueError):
            return
        if not math.isfinite(value):
            return
        self._samples.append(max(0.0, value))

    def predict(
        self,
        current_base_a: float,
        effective_limit_a: float = 100.0,
        safety_margin_a: float = 1.0,
    ) -> dict:
        try:
            current_base_a = float(current_base_a)
            effective_limit_a = float(effective_limit_a)
            safety_margin_a = float(safety_margin_a)
        except (TypeError, ValueError):
            current_base_a, effective_limit_a, safety_margin_a = 0.0, 100.0, 1.0
        if not all(math.isfinite(v) for v in (current_base_a, effective_limit_a, safety_margin_a)):
            current_base_a, effective_limit_a, safety_margin_a = 0.0, 100.0, 1.0
        if len(self._samples) < 3:
            avg = current_base_a
            slope = 0.0
        else:
            vals = list(self._samples)
            avg = sum(vals) / len(vals)
            recent_half = vals[len(vals) // 2 :]
            early_half = vals[: len(vals) // 2]
            slope = (sum(recent_half) / len(recent_half)) - (sum(early_half) / len(early_half))

        pred_5m = round(max(0.0, min(effective_limit_a, (0.6 * current_base_a + 0.4 * avg) + slope * 0.5)), 1)
        pred_15m = round(max(0.0, min(effective_limit_a, (0.4 * current_base_a + 0.6 * avg) + slope * 1.0)), 1)
        headroom_5m = round(max(0.0, effective_limit_a - pred_5m - safety_margin_a), 1)
        headroom_15m = round(max(0.0, effective_limit_a - pred_15m - safety_margin_a), 1)

        if headroom_5m < 18.0:
            risk = "high"
        elif headroom_5m < 36.0:
            risk = "medium"
        else:
            risk = "low"
        if len(self._samples) < 3:
            trend = "stable"
        elif slope > 0.5:
            trend = "rising"
        elif slope < -0.5:
            trend = "falling"
        else:
            trend = "stable"

        return {
            "current_net_base_a": round(current_base_a, 1),
            "predicted_base_5m_a": pred_5m,
            "predicted_base_15m_a": pred_15m,
            "predicted_headroom_5m_a": headroom_5m,
            "predicted_headroom_15m_a": headroom_15m,
            "congestion_risk": risk,
            "trend": trend,
            "sample_count": len(self._samples),
        }
