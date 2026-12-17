"""Shared constants, tunable thresholds, and insight builders for AI Ops Agent rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from shared.models import utc_now_iso

IEC_MIN_A = 6.0
IEC_MAX_A = 32.0
FEEDER_HARD_CAP_A = 99.0
BESS_MAX_DISCHARGE_A = 20.0
AUTO_CONFIDENCE_FLOOR = 0.80

AUTO_SAFE_ACTIONS = frozenset(
    {
        "set_fleet_cap",
        "clear_fleet_cap",
        "set_bess_discharge",
        "enable_auto_bess",
        "enable_auto_thermal",
        "rebalance_phases",
        "set_mode",
        "reset_evse",
    }
)

SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2, "ok": 3}


@dataclass(frozen=True)
class AgentThresholds:
    """Tunable rule thresholds.

    Defaults reproduce the original hard-coded values one-for-one, so the static browser demo and
    the existing behaviour are unchanged. Tests and demos can inject a variant instead of editing
    the rule bodies.
    """

    voltage_sag_v: float = 380.0
    voltage_critical_v: float = 372.0
    voltage_swell_v: float = 415.0
    thermal_knee_c: float = 65.0
    thermal_critical_c: float = 80.0
    headroom_warn_a: float = 12.0
    headroom_crit_a: float = 6.0
    imbalance_a: float = 20.0
    bess_peak_load_a: float = 50.0
    bess_min_soc_pct: float = 25.0
    bess_idle_a: float = 10.0
    release_headroom_a: float = 25.0
    offpeak_headroom_a: float = 20.0
    savings_pct: float = 10.0
    near_miss_margin: float = 0.15


THRESHOLDS = AgentThresholds()


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def make_insight(
    insight_id: str,
    severity: str,
    title: str,
    rationale: str,
    confidence: float,
    action: Optional[dict[str, Any]] = None,
    evidence: Optional[dict[str, Any]] = None,
    impact_a: float = 0.0,
) -> dict[str, Any]:
    """Build a serialisable insight in the exact shape the REST API and Web UI expect."""
    return {
        "id": insight_id,
        "severity": severity,
        "title": title,
        "rationale": rationale,
        "confidence": round(clamp(confidence, 0.0, 1.0), 2),
        "action": action,
        "evidence": evidence or {},
        "impact_a": round(impact_a, 2),
        "auto_ok": bool(
            action
            and action.get("kind") in AUTO_SAFE_ACTIONS
            and confidence >= AUTO_CONFIDENCE_FLOOR
            and (severity in ("critical", "warning") or action.get("kind") in ("clear_fleet_cap", "enable_auto_bess"))
        ),
        "created_at": utc_now_iso(),
    }
