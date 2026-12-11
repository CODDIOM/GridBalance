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
import urllib.request
from typing import TYPE_CHECKING, Any, Optional

from backend.agent_actions import apply_action
from backend.agent_rules import (
    AUTO_CONFIDENCE_FLOOR,
    BESS_MAX_DISCHARGE_A,
    FEEDER_HARD_CAP_A,
    IEC_MAX_A,
    IEC_MIN_A,
    build_insights,
)
from backend.load_balancer import evse_phases
from shared.config import GRID_CONFIG
from shared.models import EVSEStatus, utc_now_iso

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState

AGENT_MODES = ("off", "shadow", "auto")
DEFAULT_ASSESS_EVERY_N_CYCLES = 5


class AIOpsAgent:
    """Rule-based operations agent that watches the feeder and recommends/executes actions."""

    def __init__(self) -> None:
        self.mode: str = "shadow"
        self.insights: list[dict[str, Any]] = []
        self.log: list[dict[str, Any]] = []
        self.last_run_iso: Optional[str] = None
        self.apply_count: int = 0
        self.cycles_since_assess: int = DEFAULT_ASSESS_EVERY_N_CYCLES
        self.assess_every_n_cycles: int = DEFAULT_ASSESS_EVERY_N_CYCLES
        self.narrative: str = "Agent idle — awaiting first control cycle."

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
            "llm_narration": bool(os.getenv("GRIDBALANCE_LLM_BASE_URL")),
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
        net_base = max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a)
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
            "fleet_cap_a": core.agent_cap_a,
            "headroom_a": round(max(0.0, eff_limit - core.safety_margin_a - net_base), 2),
            "forecast": core.get_forecast(),
            "active_evses": [e.evse_id for e in active],
            "active_count": len(active),
            "offline_evses": offline,
            "allocation_mode": core.allocation_mode.value,
        }

    # -------------------------------------------------------------- reasoning
    def assess(self, core: "ControlCoreState") -> list[dict[str, Any]]:
        """Run every rule against live telemetry and cache the ranked recommendations."""
        ctx = self._context(core)
        self.insights = build_insights(ctx)
        self.last_run_iso = utc_now_iso()
        self.narrative = self._narrate(ctx)
        return self.insights

    def _narrate(self, ctx: dict[str, Any]) -> str:
        top = self.insights[0] if self.insights else None
        local = (
            f"Feeder {ctx['net_base_a']:.1f} A base · {ctx['headroom_a']:.1f} A headroom · "
            f"{ctx['temp_c']:.1f} °C · {ctx['voltage_v']:.1f} V · "
            f"risk {ctx['forecast'].get('congestion_risk', 'low')}."
        )
        lead = f"{top['title']}. {local}" if top else local
        remote = self._llm_narration(ctx)
        return f"{remote} {lead}".strip() if remote else lead

    def _llm_narration(self, ctx: dict[str, Any]) -> Optional[str]:
        """Best-effort OpenAI-compatible narration; silently skipped when unconfigured/offline."""
        base_url = os.getenv("GRIDBALANCE_LLM_BASE_URL")
        if not base_url:
            return None
        payload = {
            "model": os.getenv("GRIDBALANCE_LLM_MODEL", "gpt-4o-mini"),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are the GridBalance EV charging operations agent. "
                        "Summarise the situation in one sentence (max 30 words) for an operator."
                    ),
                },
                {"role": "user", "content": json.dumps({"telemetry": ctx, "insights": self.insights[:3]})},
            ],
            "temperature": 0.2,
            "max_tokens": 80,
        }
        request = urllib.request.Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {os.getenv('GRIDBALANCE_LLM_API_KEY', 'local')}",
            },
            method="POST",
        )
        try:  # pragma: no cover - network path, exercised only with a live endpoint
            with urllib.request.urlopen(request, timeout=2.5) as response:
                body = json.loads(response.read().decode("utf-8"))
            return str(body["choices"][0]["message"]["content"]).strip()
        except Exception:  # noqa: BLE001 - narration must never break the control loop
            return None

    # ---------------------------------------------------------------- acting
    def tick(self, core: "ControlCoreState") -> list[dict[str, Any]]:
        """Periodic perception pass driven by the 2 s control loop."""
        self.cycles_since_assess += 1
        if self.cycles_since_assess < self.assess_every_n_cycles:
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

    def _auto_execute(
        self, core: "ControlCoreState", insights: list[dict[str, Any]]
    ) -> Optional[dict[str, Any]]:
        for insight in insights:
            if not insight["auto_ok"] or not insight["action"]:
                continue
            result = self.apply(core, insight["id"], trigger_cycle=False)
            if result.get("applied"):
                return result
        return None

    def apply(self, core: "ControlCoreState", insight_id: str, trigger_cycle: bool = True) -> dict[str, Any]:
        """Execute one cached recommendation through the safety guardrails."""
        insight = next((i for i in self.insights if i["id"] == insight_id), None)
        if insight is None:
            return {"applied": False, "reason": f"Unknown insight '{insight_id}'."}
        action = insight["action"]
        if not action:
            return {"applied": False, "reason": "Insight is informational only (no action)."}

        applied, reason, detail = apply_action(core, action)
        if not applied:
            return {"applied": False, "reason": reason}

        self.apply_count += 1
        core.add_alert("info", "ai-agent", f"AI Ops Agent applied: {action['label']}.")
        self._log_event("action", str(action["label"]), insight_id=insight_id, detail=detail)
        if trigger_cycle:
            core.run_control_cycle()
        return {"applied": True, "insight_id": insight_id, "action": action["label"], "detail": detail}
