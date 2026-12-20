"""Outcome memory: the AI Ops Agent learns how reliable each of its rules has been.

Every applied action is stored with the feeder state before and after it ran, and every operator
dismissal is stored as a failed observation. The next time the same rule fires, its confidence is
re-estimated with a Beta-style posterior:

    posterior = (successes + PRIOR_STRENGTH * base_confidence) / (samples + PRIOR_STRENGTH)
    adjusted  = posterior + QUALITY_WEIGHT * quality

That is a deliberately conservative shrinkage estimator: a single lucky win cannot inflate a
rule to 100%, and a rule that keeps failing slowly loses authority. ``quality`` is the
multi-objective term: it rewards recovered headroom and saved TL/h, so a rule that "succeeds"
only because the feeder stayed inside the envelope still has to earn its confidence back.
The prior mean is the rule's static confidence, so with no history the agent behaves exactly
as before.
"""

from __future__ import annotations

from typing import Any

PRIOR_STRENGTH = 4.0
MIN_SAMPLES_FOR_TRUST = 3
QUALITY_WEIGHT = 0.05
HEADROOM_SATURATION_A = 5.0
COST_SATURATION_TL_PER_H = 5.0


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return default


def quality_score(headroom_gain_a: float, cost_delta_tl_per_h: float) -> float:
    """Map measured feeder improvements to ``[-1, 1]`` so confidence moves by at most 5 points.

    ``headroom_gain_a`` is positive when the action freed capacity. ``cost_delta_tl_per_h`` is
    negative when the action saved money, so it is negated before normalisation.
    """
    gain = max(-1.0, min(1.0, headroom_gain_a / HEADROOM_SATURATION_A))
    saving = max(-1.0, min(1.0, -cost_delta_tl_per_h / COST_SATURATION_TL_PER_H))
    return round(0.5 * gain + 0.5 * saving, 4)


def calibrate(rule_id: str, base_confidence: float, stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Blend the rule's static confidence with its measured success rate and quality."""
    bucket = stats.get(rule_id) or {}
    if not isinstance(bucket, dict):
        bucket = {}
    samples = _int(bucket.get("samples", 0))
    successes = _int(bucket.get("successes", 0))
    if samples <= 0:
        return {
            "confidence": round(base_confidence, 2),
            "base_confidence": round(base_confidence, 2),
            "memory": {"samples": 0, "success_rate": None, "trusted": False},
        }

    gain = _float(bucket.get("avg_headroom_gain_a", 0.0))
    cost_delta = _float(bucket.get("avg_cost_delta_tl", 0.0))
    quality = quality_score(gain, cost_delta)
    rate = successes / samples
    posterior = (successes + PRIOR_STRENGTH * base_confidence) / (samples + PRIOR_STRENGTH)
    adjusted = posterior + QUALITY_WEIGHT * quality
    return {
        "confidence": round(max(0.0, min(1.0, adjusted)), 2),
        "base_confidence": round(base_confidence, 2),
        "memory": {
            "samples": samples,
            "success_rate": round(rate, 3),
            "trusted": samples >= MIN_SAMPLES_FOR_TRUST,
            "avg_headroom_gain_a": round(gain, 2),
            "avg_cost_delta_tl_per_h": round(cost_delta, 3),
            "quality": quality,
        },
    }


def summarise(stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-rule stats into a status payload for the Web UI / REST."""
    rules: list[dict[str, Any]] = []
    for rule_id, bucket in stats.items():
        if not isinstance(bucket, dict):
            bucket = {}
        samples = _int(bucket.get("samples", 0))
        successes = _int(bucket.get("successes", 0))
        gain = _float(bucket.get("avg_headroom_gain_a", 0.0))
        cost_delta = _float(bucket.get("avg_cost_delta_tl", 0.0))
        rules.append(
            {
                "rule_id": rule_id,
                "samples": samples,
                "successes": successes,
                "success_rate": round(successes / samples, 3) if samples else None,
                "avg_headroom_gain_a": round(gain, 2),
                "avg_cost_delta_tl": round(cost_delta, 3),
                "quality": quality_score(gain, cost_delta) if samples else 0.0,
                "trusted": samples >= MIN_SAMPLES_FOR_TRUST,
            }
        )
    rules.sort(key=lambda r: (-int(r["samples"]), r["rule_id"]))
    total = sum(r["samples"] for r in rules)
    wins = sum(r["successes"] for r in rules)
    return {
        "prior_strength": PRIOR_STRENGTH,
        "min_samples_for_trust": MIN_SAMPLES_FOR_TRUST,
        "total_outcomes": total,
        "overall_success_rate": round(wins / total, 3) if total else None,
        "rules": rules,
    }
