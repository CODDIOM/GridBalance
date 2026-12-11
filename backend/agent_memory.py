"""Outcome memory: the AI Ops Agent learns how reliable each of its rules has been.

Every applied action is stored with the feeder state before and after it ran. The next time
the same rule fires, its confidence is re-estimated with a Beta-style posterior:

    posterior = (successes + PRIOR_STRENGTH * base_confidence) / (samples + PRIOR_STRENGTH)

That is a deliberately conservative shrinkage estimator: a single lucky win cannot inflate a
rule to 100%, and a rule that keeps failing slowly loses authority. The prior mean is the
rule's static confidence, so with no history the agent behaves exactly as before.
"""

from __future__ import annotations

from typing import Any

PRIOR_STRENGTH = 4.0
MIN_SAMPLES_FOR_TRUST = 3


def calibrate(rule_id: str, base_confidence: float, stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Blend the rule's static confidence with its measured success rate."""
    bucket = stats.get(rule_id) or {}
    samples = int(bucket.get("samples", 0) or 0)
    successes = int(bucket.get("successes", 0) or 0)
    if samples <= 0:
        return {
            "confidence": round(base_confidence, 2),
            "base_confidence": round(base_confidence, 2),
            "memory": {"samples": 0, "success_rate": None, "trusted": False},
        }

    rate = successes / samples
    posterior = (successes + PRIOR_STRENGTH * base_confidence) / (samples + PRIOR_STRENGTH)
    return {
        "confidence": round(max(0.0, min(1.0, posterior)), 2),
        "base_confidence": round(base_confidence, 2),
        "memory": {
            "samples": samples,
            "success_rate": round(rate, 3),
            "trusted": samples >= MIN_SAMPLES_FOR_TRUST,
            "avg_headroom_gain_a": round(float(bucket.get("avg_headroom_gain_a", 0.0) or 0.0), 2),
        },
    }


def summarise(stats: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-rule stats into a status payload for the Web UI / REST."""
    rules: list[dict[str, Any]] = []
    for rule_id, bucket in stats.items():
        samples = int(bucket.get("samples", 0) or 0)
        successes = int(bucket.get("successes", 0) or 0)
        rules.append(
            {
                "rule_id": rule_id,
                "samples": samples,
                "successes": successes,
                "success_rate": round(successes / samples, 3) if samples else None,
                "avg_headroom_gain_a": round(float(bucket.get("avg_headroom_gain_a", 0.0) or 0.0), 2),
                "avg_cost_delta_tl": round(float(bucket.get("avg_cost_delta_tl", 0.0) or 0.0), 3),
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
