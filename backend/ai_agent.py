"""Autonomous AI Ops Agent (perceive -> reason -> act) for the GridBalance control core.

The agent is deliberately *explainable* and *deterministic*: every recommendation carries the
evidence it was derived from, a confidence score, and an optional executable action. Reasoning
rules live in :mod:`backend.agent_rules`, and every mutation is funnelled through the guardrailed
executor in :mod:`backend.agent_actions`, so the agent can never breach the electrical safety
envelope (IEC 61851-1 ``6 A - 32 A`` per EVSE, ``<= 99 A`` feeder).

Optional LLM narration: set ``GRIDBALANCE_LLM_BASE_URL`` (+ ``GRIDBALANCE_LLM_API_KEY``) to an
OpenAI-compatible endpoint and the agent enriches its human-readable summary. Without it the agent
stays fully offline and uses deterministic templates.
"""

from __future__ import annotations

import json
import os
import time
from typing import TYPE_CHECKING, Any, Optional

from backend.agent_actions import apply_action
from backend.agent_memory import calibrate, quality_score, summarise
from backend.agent_narration import NarrationWorker
from backend.agent_rules import (
    AUTO_CONFIDENCE_FLOOR,
    BESS_MAX_DISCHARGE_A,
    FEEDER_HARD_CAP_A,
    IEC_MAX_A,
    IEC_MIN_A,
    build_insights,
    collect_near_misses,
    finalise_insight,
)
from backend.agent_v2g import maybe_auto_v2g
from backend.load_balancer import evse_phases
from backend.smart_planner import build_plan, current_hour
from shared.config import GRID_CONFIG, three_phase_kw
from shared.models import EVSEStatus, utc_now_iso

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState

AGENT_MODES = ("off", "shadow", "auto")
DEFAULT_ASSESS_EVERY_N_CYCLES = 5
AUTO_REPEAT_COOLDOWN_S = 300.0


def _outcome_quality(before: dict[str, float], after: dict[str, float]) -> float:
    """Score one action, crediting the headroom that a tighter envelope gives back.

    A fleet cap lowers the feeder envelope, so raw headroom drops even when the action helped.
    The success test already adds that lost envelope back, and the score must use the same basis.
    """
    envelope_gain_a = before["effective_limit_a"] - after["effective_limit_a"]
    headroom_gain_a = after["headroom_a"] - before["headroom_a"] + max(0.0, envelope_gain_a)
    return quality_score(headroom_gain_a, after["cost_tl_per_hour"] - before["cost_tl_per_hour"])


NARRATION_PROMPT = (
    "You are the GridBalance EV charging operations agent. "
    "Summarise the situation in one sentence (max 30 words) for an operator. "
    "Use only numbers from the allowed list you are given, copied exactly as written; "
    "never invent, convert, or round a number, and leave a number out if you are unsure."
)


def _default_mode() -> str:
    """Autonomy the agent starts with; ``GRIDBALANCE_AGENT_MODE`` lets a site pin Autopilot."""
    wanted = os.getenv("GRIDBALANCE_AGENT_MODE", "").strip().lower()
    return wanted if wanted in AGENT_MODES else "shadow"


class AIOpsAgent:
    """Rule-based operations agent that watches the feeder and recommends/executes actions."""

    def __init__(self) -> None:
        self.mode: str = _default_mode()
        self.insights: list[dict[str, Any]] = []
        self.log: list[dict[str, Any]] = []
        self.last_run_iso: Optional[str] = None
        self.apply_count: int = 0
        self._auto_applied_at: dict[str, float] = {}
        self.cycles_since_assess: int = DEFAULT_ASSESS_EVERY_N_CYCLES
        self.assess_every_n_cycles: int = DEFAULT_ASSESS_EVERY_N_CYCLES
        self.narrative: str = "Agent idle — awaiting first control cycle."
        self.near_misses: list[dict[str, Any]] = []
        self._last_memory_stats: dict[str, dict[str, Any]] = {}
        # LLM narration runs in a worker so the 2 s control loop never waits on the network.
        self.narration = NarrationWorker(NARRATION_PROMPT)

    # ------------------------------------------------------------------ state
    def set_mode(self, mode: str) -> str:
        normalized = mode.strip().lower()
        if normalized not in AGENT_MODES:
            raise ValueError(f"Unsupported agent mode: {mode}")
        self.mode = normalized
        self._log_event("mode", f"Autonomy mode set to '{normalized}'.")
        return self.mode

    @property
    def active_insights(self) -> list[dict[str, Any]]:
        return [i for i in self.insights if i["severity"] != "ok"]

    def status(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "narrative": self.narrative,
            "last_run": self.last_run_iso,
            "insight_count": len(self.active_insights),
            "apply_count": self.apply_count,
            "guardrails": {
                "evse_min_a": IEC_MIN_A,
                "evse_max_a": IEC_MAX_A,
                "feeder_hard_cap_a": FEEDER_HARD_CAP_A,
                "bess_max_discharge_a": BESS_MAX_DISCHARGE_A,
                "auto_confidence_floor": AUTO_CONFIDENCE_FLOOR,
            },
            "insights": self.insights[:6],
            "log": self.log[:10],
            "memory": summarise(self._last_memory_stats),
            "near_misses": self.near_misses[:3],
            "llm_narration": bool(os.getenv("GRIDBALANCE_LLM_BASE_URL")),
            "narration": self.narration.info(),
        }

    def _log_event(self, kind: str, message: str, **extra: Any) -> None:
        entry = {"timestamp": utc_now_iso(), "kind": kind, "message": message}
        entry.update(extra)
        self.log.insert(0, entry)
        self.log = self.log[:50]

    # ------------------------------------------------------------- perception
    def _context(self, core: "ControlCoreState") -> dict[str, Any]:
        eff_limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        evses = [core.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
        active = [e for e in evses if e.connected_vehicle and e.status != EVSEStatus.OFFLINE]
        offline = [e.evse_id for e in evses if e.status == EVSEStatus.OFFLINE]
        v2g_total = sum(e.v2g_discharge_a for e in evses if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE)
        net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g_total)
        phase_loads = {
            phase: net_base + sum(e.current_a for e in evses if phase in evse_phases(e))
            for phase in ("L1", "L2", "L3")
        }
        tariff_tier, tariff_rate = core._tou_tariff()
        return {
            "eff_limit_a": round(eff_limit, 2),
            "safety_margin_a": core.safety_margin_a,
            "base_load_a": round(core.base_load_a, 2),
            "net_base_a": round(net_base, 2),
            "solar_a": round(core.solar_generation_a, 2),
            "bess_a": round(core.bess_discharge_a, 2),
            "bess_soc_pct": round(core.bess_soc_pct, 1),
            "temp_c": round(core.transformer_temp_c, 1),
            "voltage_v": round(core.voltage_v, 1),
            "imbalance_a": round(max(phase_loads.values()) - min(phase_loads.values()), 2),
            "tariff_tier": tariff_tier,
            "tariff_rate": tariff_rate,
            "auto_bess": core.auto_bess_enabled,
            "auto_thermal": core.auto_thermal_enabled,
            "fleet_cap_a": core.agent_cap_a, "admin_override": core.admin_override,
            "headroom_a": round(max(0.0, eff_limit - core.safety_margin_a - net_base), 2),
            "forecast": core.get_forecast(),
            "plan": self._plan_summary(core),
            "active_evses": [e.evse_id for e in active],
            "active_count": len(active),
            "offline_evses": offline,
            "allocation_mode": core.allocation_mode.value,
        }

    # -------------------------------------------------------------- reasoning
    @staticmethod
    def _plan_summary(core: "ControlCoreState") -> dict[str, Any]:
        """Compact form of the predictive schedule (``/api/ai/plan``) used by the look-ahead rule.

        The planner is advisory, so a failure here must never disturb the control loop: any problem
        simply yields an empty plan and the rules fall back to their real-time evidence.
        """
        try:
            evses = [e.model_dump(mode="json") for e in core.evses.values()]
            if not any(e.get("connected_vehicle") and e.get("status") != "offline" for e in evses):
                return {}
            limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
            plan = build_plan(
                evses=evses,
                now_hour=current_hour(core),
                current_gross_a=core.base_load_a,
                feeder_limit_a=limit,
                margin_a=core.safety_margin_a,
                tariffs=core.tariff_rates,
                spot_price=core.spot_price_override_tl,
                voltage_v=core.voltage_v,
            )
            summary = plan.get("summary") or {}
            vehicles = plan.get("evses") or []
            infeasible = [v["evse_id"] for v in vehicles if not v.get("feasible", True)]
            slots = plan.get("slots") or []
            peak_slot = max(slots, key=lambda s: s.get("planned_total_a", 0.0)) if slots else None
            return {
                "all_feasible": bool(summary.get("all_feasible", True)),
                "evs_planned": int(summary.get("evs_planned", 0)),
                "savings_tl": round(float(summary.get("savings_tl", 0.0)), 2),
                "savings_pct": round(float(summary.get("savings_pct", 0.0)), 2),
                "planned_cost_tl": round(float(summary.get("planned_cost_tl", 0.0)), 2),
                "asap_cost_tl": round(float(summary.get("asap_cost_tl", 0.0)), 2),
                "peak_planned_total_a": round(float(summary.get("peak_planned_total_a", 0.0)), 1),
                "peak_slot_hour": round(float(peak_slot["hour"]), 2) if peak_slot else None,
                "limit_a": round(float(limit), 1),
                "infeasible": infeasible,
                "shortfall_kwh": round(sum(float(v.get("shortfall_kwh", 0.0)) for v in vehicles), 2),
            }
        except Exception:  # noqa: BLE001 - advisory path, never break the agent
            return {}

    def assess(self, core: "ControlCoreState") -> list[dict[str, Any]]:
        """Run every rule against live telemetry and cache the ranked recommendations."""
        ctx = self._context(core)
        insights = build_insights(ctx)
        self.near_misses = collect_near_misses(ctx, insights)
        stats = self._outcome_stats(core)
        self._last_memory_stats = stats
        for insight in insights:
            calibration = calibrate(insight["id"], float(insight["confidence"]), stats)
            insight["confidence"] = calibration["confidence"]
            insight["base_confidence"] = calibration["base_confidence"]
            insight["memory"] = calibration["memory"]
            finalise_insight(insight)
        self.insights = insights
        self.last_run_iso = utc_now_iso()
        self.narrative = self._narrate(ctx)
        return self.insights

    @staticmethod
    def _outcome_stats(core: "ControlCoreState") -> dict[str, dict[str, Any]]:
        db = getattr(core, "db", None)
        if db is None or not hasattr(db, "agent_outcome_stats"):
            return {}
        try:
            return db.agent_outcome_stats()
        except Exception:  # noqa: BLE001 - memory must never break the control loop
            return {}

    def _narrate(self, ctx: dict[str, Any]) -> str:
        top = self.insights[0] if self.insights else None
        local = (
            f"Feeder {ctx['net_base_a']:.1f} A base · {ctx['headroom_a']:.1f} A headroom · "
            f"{ctx['temp_c']:.1f} °C · {ctx['voltage_v']:.1f} V · "
            f"risk {ctx['forecast'].get('congestion_risk', 'low')}."
        )
        lead = f"{top['title']}. {local}" if top else local
        remote = self._narration(ctx)
        return f"{remote} {lead}".strip() if remote else lead

    def _narration(self, ctx: dict[str, Any]) -> Optional[str]:
        """Ask the background worker for a cached sentence (never blocks the control loop)."""
        payload = {
            "telemetry": ctx,
            "insights": [
                {"id": i["id"], "title": i["title"], "severity": i["severity"], "confidence": i["confidence"]}
                for i in self.insights[:3]
            ],
        }
        return self.narration.sentence(payload)

    # ---------------------------------------------------------------- acting
    def tick(self, core: "ControlCoreState") -> list[dict[str, Any]]:
        """Periodic perception pass driven by the 2 s control loop."""
        self.cycles_since_assess += 1
        urgent = self.mode == "auto" and any(e.status == EVSEStatus.OFFLINE for e in core.evses.values())
        if not urgent and self.cycles_since_assess < self.assess_every_n_cycles:
            return self.insights
        self.cycles_since_assess = 0
        insights = self.assess(core)
        if self.mode == "auto":
            self._auto_execute(core, insights)
        return insights

    def run_once(self, core: "ControlCoreState") -> dict[str, Any]:
        """Force a reasoning cycle (operator button / REST call)."""
        self.cycles_since_assess = 0
        insights = self.assess(core)
        executed = self._auto_execute(core, insights) if self.mode == "auto" else None
        self._log_event("assess", f"Assessed {len(insights)} insight(s); top: {insights[0]['title']}.")
        return {"insights": insights, "narrative": self.narrative, "executed": executed, "mode": self.mode}

    def _auto_execute(self, core: "ControlCoreState", insights: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
        now, healed = time.monotonic(), None
        ordered = sorted(insights, key=lambda i: 0 if (i.get("action") or {}).get("kind") == "reset_evse" else 1)
        for insight in ordered:
            if not insight["auto_ok"] or not insight["action"]:
                continue
            fingerprint = json.dumps(insight["action"], sort_keys=True, default=str)
            last = self._auto_applied_at.get(fingerprint)
            cooldown = 4.0 if insight["action"].get("kind") == "reset_evse" else AUTO_REPEAT_COOLDOWN_S
            if last is not None and now - last < cooldown:
                continue
            result = self.apply(core, insight["id"], trigger_cycle=False)
            if result.get("applied"):
                self._auto_applied_at[fingerprint] = now
                if insight["action"].get("kind") == "reset_evse":
                    healed = result
                    continue
                return result
        if healed is not None:
            return healed
        return maybe_auto_v2g(self, core, now, AUTO_REPEAT_COOLDOWN_S) or self._auto_sync_schedule(core, now)

    def _auto_sync_schedule(self, core: "ControlCoreState", now: float) -> Optional[dict[str, Any]]:
        """Autonomously sync AI Planner priorities & OCPP caps when ToU savings >= 15%."""
        last = self._auto_applied_at.get("auto:ai_schedule")
        if (last is not None and now - last < AUTO_REPEAT_COOLDOWN_S) or core._tou_tariff()[0] == "off_peak":
            return None
        evses = [e.model_dump(mode="json") for e in core.evses.values()]
        if not any(e.get("connected_vehicle") and e.get("status") != "offline" for e in evses):
            return None
        limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        plan = build_plan(
            evses=evses, now_hour=current_hour(core), current_gross_a=core.base_load_a,
            feeder_limit_a=limit, margin_a=core.safety_margin_a, tariffs=core.tariff_rates,
            spot_price=core.spot_price_override_tl, voltage_v=core.voltage_v,
        )
        summary = plan.get("summary") or {}
        if not summary.get("all_feasible") or float(summary.get("savings_pct") or 0.0) < 15.0:
            return None
        lbl = f"Sync AI schedule ({float(summary.get('savings_pct') or 0.0):.1f}% save)"
        action: dict[str, Any] = {"kind": "apply_ai_schedule", "label": lbl, "params": {"plan": plan}}
        before = self._feeder_metrics(core)
        applied, _, detail = apply_action(core, action)
        if not applied:
            return None
        self._auto_applied_at["auto:ai_schedule"] = now
        self.apply_count += 1
        self._log_event("action", lbl, insight_id="R12-plan-savings", detail=detail)
        after = self._feeder_metrics(core)
        synth = {"id": "R12-plan-savings", "severity": "info", "confidence": 0.8, "action": action}
        self._record_outcome(core, synth, before, after, "ai-agent")
        return {"applied": True, "insight_id": "R12-plan-savings", "action": lbl, "detail": detail}

    @staticmethod
    def _feeder_metrics(core: "ControlCoreState") -> dict[str, float]:
        """Feeder state used to score an action before/after it runs."""
        effective = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        if core.agent_cap_a is not None:
            effective = round(min(effective, core.agent_cap_a), 1)
        v2g = sum(
            e.v2g_discharge_a
            for e in core.evses.values()
            if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE
        )
        net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - v2g)
        ev_draw = sum(e.current_a for e in core.evses.values())
        total = round(net_base + ev_draw, 2)
        _, rate = core._tou_tariff()  # noqa: SLF001 - read-only tariff probe
        return {
            "headroom_a": round(max(0.0, effective - core.safety_margin_a - total), 2),
            "managed_total_a": total,
            "effective_limit_a": effective,
            "exceeded": total > effective - core.safety_margin_a + 0.05,
            "cost_tl_per_hour": round(three_phase_kw(total, core.voltage_v) * rate, 3),
        }

    def _record_outcome(
        self,
        core: "ControlCoreState",
        insight: dict[str, Any],
        before: dict[str, float],
        after: dict[str, float],
        operator: str = "ai-agent",
    ) -> None:
        db = getattr(core, "db", None)
        if db is None or not hasattr(db, "log_agent_outcome"):
            return
        success = (not after["exceeded"]) and (
            after["headroom_a"] + max(0.0, before["effective_limit_a"] - after["effective_limit_a"])
            >= before["headroom_a"] - 0.1
        )
        quality = _outcome_quality(before, after)
        try:
            db.log_agent_outcome(
                {
                    "timestamp": utc_now_iso(),
                    "insight_id": insight["id"],
                    "action_kind": str(insight["action"]["kind"]),
                    "severity": insight["severity"],
                    "confidence": float(insight["confidence"]),
                    "headroom_before_a": before["headroom_a"],
                    "headroom_after_a": after["headroom_a"],
                    "managed_total_before_a": before["managed_total_a"],
                    "managed_total_after_a": after["managed_total_a"],
                    "cost_before_tl_per_hour": before["cost_tl_per_hour"],
                    "cost_after_tl_per_hour": after["cost_tl_per_hour"],
                    "exceeded": after["exceeded"],
                    "success": success,
                    "operator": operator,
                    "note": str(insight["action"]["label"]),
                }
            )
        except Exception:  # noqa: BLE001 - memory is best-effort telemetry
            return
        self._log_event(
            "outcome",
            f"{insight['id']} {'improved' if success else 'underperformed'} "
            f"(headroom {before['headroom_a']:.1f} → {after['headroom_a']:.1f} A, quality {quality:+.2f}).",
            success=success,
            quality=quality,
        )
        self._last_memory_stats = self._outcome_stats(core)

    def apply(
        self,
        core: "ControlCoreState",
        insight_id: str,
        trigger_cycle: bool = True,
        operator: str = "ai-agent",
    ) -> dict[str, Any]:
        """Execute one cached recommendation through the safety guardrails."""
        insight = next((i for i in self.insights if i["id"] == insight_id), None)
        if insight is None:
            return {"applied": False, "reason": f"Unknown insight '{insight_id}'."}
        action = insight["action"]
        if not action:
            return {"applied": False, "reason": "Insight is informational only (no action)."}

        before = self._feeder_metrics(core)
        applied, reason, detail = apply_action(core, action)
        if not applied:
            return {"applied": False, "reason": reason}

        self.apply_count += 1
        core.add_alert("info", "ai-agent", f"AI Ops Agent applied: {action['label']}.")
        self._log_event("action", str(action["label"]), insight_id=insight_id, detail=detail)
        if trigger_cycle:
            core.run_control_cycle()
        after = self._feeder_metrics(core)
        self._record_outcome(core, insight, before, after, operator)
        return {
            "applied": True,
            "insight_id": insight_id,
            "action": action["label"],
            "detail": detail,
            "outcome": {
                "success": (not after["exceeded"])
                and (
                    after["headroom_a"]
                    + max(0.0, before["effective_limit_a"] - after["effective_limit_a"])
                    >= before["headroom_a"] - 0.1
                ),
                "headroom_before_a": before["headroom_a"],
                "headroom_after_a": after["headroom_a"],
                "managed_total_after_a": after["managed_total_a"],
                "quality": _outcome_quality(before, after),
            },
        }

    def dismiss(
        self,
        core: "ControlCoreState",
        insight_id: str,
        operator: str = "operator",
    ) -> dict[str, Any]:
        """Record an operator dismissal so a noisy rule slowly loses confidence.

        A dismissal is stored as a failed observation with no feeder change, which keeps the
        outcome memory honest: the agent learns from the recommendations people ignore, not only
        from the ones they apply.
        """
        insight = next((i for i in self.insights if i["id"] == insight_id), None)
        if insight is None:
            return {"dismissed": False, "reason": f"Unknown insight '{insight_id}'."}
        metrics = self._feeder_metrics(core)
        db = getattr(core, "db", None)
        if db is not None and hasattr(db, "log_agent_outcome"):
            try:
                db.log_agent_outcome(
                    {
                        "timestamp": utc_now_iso(),
                        "insight_id": insight_id,
                        "action_kind": str((insight.get("action") or {}).get("kind", "none")),
                        "severity": insight["severity"],
                        "confidence": float(insight["confidence"]),
                        "headroom_before_a": metrics["headroom_a"],
                        "headroom_after_a": metrics["headroom_a"],
                        "managed_total_before_a": metrics["managed_total_a"],
                        "managed_total_after_a": metrics["managed_total_a"],
                        "cost_before_tl_per_hour": metrics["cost_tl_per_hour"],
                        "cost_after_tl_per_hour": metrics["cost_tl_per_hour"],
                        "exceeded": metrics["exceeded"],
                        "success": False,
                        "operator": operator,
                        "note": "operator-dismissed",
                    }
                )
            except Exception:  # noqa: BLE001 - memory is best-effort telemetry
                return {"dismissed": False, "reason": "Could not persist the dismissal."}
        self._last_memory_stats = self._outcome_stats(core)
        self._log_event("dismiss", f"{insight_id} dismissed by {operator}.", success=False)
        return {
            "dismissed": True,
            "insight_id": insight_id,
            "memory": self._last_memory_stats.get(insight_id, {}),
        }
