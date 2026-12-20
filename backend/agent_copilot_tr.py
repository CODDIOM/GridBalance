"""Turkish localization and direct command execution helpers for the AI Copilot."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Optional

from backend.agent_actions import apply_plan_to_core
from backend.smart_planner import build_plan, current_hour, window_minutes
from shared.models import AllocationMode

if TYPE_CHECKING:  # pragma: no cover - typing only
    from backend.control_core import ControlCoreState

_TR_CHARS = re.compile(r"[çğıöşü]")
_TR_WORDS = {"nedir", "nasıl", "kadar", "tüm", "veya", "aç", "kapat", "durum", "gece", "maliyet", "planı", "plani", "hemen"}


def _n(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def is_turkish(question: str) -> bool:
    """Return True when the operator wrote in Turkish."""
    q = str(question or "").lower()
    if _TR_CHARS.search(q):
        return True
    tokens = set(re.findall(r"[a-z0-9]+", q))
    return bool(tokens & _TR_WORDS)


def detect_command(question: str) -> Optional[str]:
    """Identify an explicit high-level grid command in chat, if any."""
    q = str(question or "").lower()
    if ("autopilot" in q or "otopilot" in q) and any(w in q for w in ("off", "disable", "stop", "kapat", "durdur")):
        return "autopilot_off"
    if "autopilot" in q or "otopilot" in q:
        return "autopilot_on"
    if any(w in q for w in ("plan", "schedule", "zaman")) and any(w in q for w in ("apply", "uygula", "onayla")):
        return "apply_plan"
    return None


def execute_command(
    core: "ControlCoreState",
    cmd: str,
    allow_actions: bool,
    operator: str,
    tr: bool,
) -> tuple[str, dict[str, Any], list[str]]:
    """Preview or execute a direct Copilot grid command inside safety guardrails."""
    labels = {
        "apply_plan": ("Apply overnight AI charging plan", "Gece AI şarj planını uygula"),
        "autopilot_on": ("Enable Unified Autopilot (SoC + Auto-BESS + Thermal + AI)", "Birleşik Otopilotu Aç (SoC + BESS + Termal + AI)"),
        "autopilot_off": ("Disable Unified Autopilot (return to Shadow)", "Birleşik Otopilotu Kapat (Gölge moda dön)"),
    }
    lbl = labels[cmd][1 if tr else 0]
    facts: dict[str, Any] = {"copilot_cmd": cmd, "action": lbl, "applied": False, "requires_confirmation": not allow_actions}
    if not allow_actions:
        msg = (
            f"Komutu uygulamaya hazırım: '{lbl}'. Onaylamak için Onayla ve Uygula düğmesine basın."
            if tr
            else f"Ready to execute '{lbl}'. Press Confirm & Execute (or send allow_actions=true) to proceed."
        )
        return msg, facts, ["/api/agent/ask"]

    if cmd == "apply_plan":
        hour = current_hour(core)
        override = window_minutes("overnight", hour)
        evses = [{**e.model_dump(mode="json"), "departure_minutes": override} for e in core.evses.values()] if override else [e.model_dump(mode="json") for e in core.evses.values()]
        limit = core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v)
        plan = build_plan(
            evses=evses, now_hour=hour, current_gross_a=core.base_load_a, feeder_limit_a=limit,
            margin_a=core.safety_margin_a, tariffs=core.tariff_rates, spot_price=core.spot_price_override_tl, voltage_v=core.voltage_v,
        )
        res = apply_plan_to_core(core, plan, operator=operator, trigger_cycle=True)
        facts.update({"applied": bool(res.get("applied")), "requires_confirmation": False, "evses_updated": len(res.get("evses_updated") or [])})
        if not res.get("applied"):
            msg = "Şarj bekleyen bağlı araç bulunmadığından plan uygulanamadı." if tr else str(res.get("reason"))
            return msg, facts, ["/api/ai/apply"]
        sav = _n((plan.get("summary") or {}).get("savings_tl", 0.0))
        msg = (
            f"AI gece şarj planı {len(res['evses_updated'])} cihaza uygulandı (tahmini tasarruf {sav:.2f} TL)."
            if tr
            else f"Applied AI overnight schedule to {len(res['evses_updated'])} EVSE(s) (est. saving {sav:.2f} TL)."
        )
        return msg, facts, ["/api/ai/apply", "/api/agent/status"]

    enable = cmd == "autopilot_on"
    core.allocation_mode = AllocationMode.SOC_PRIORITY if enable else AllocationMode.EQUAL
    core.auto_bess_enabled = enable
    core.auto_thermal_enabled = enable
    mode = "auto" if enable else "shadow"
    core.ai_agent.set_mode(mode)
    if hasattr(core.db, "set_agent_setting"):
        core.db.set_agent_setting("mode", mode)
    core.add_alert("info", "ai-agent", f"Unified Autopilot {'enabled' if enable else 'disabled'} via copilot by {operator}.")
    core.run_control_cycle()
    facts.update({"applied": True, "requires_confirmation": False, "agent_mode": mode})
    msg = (
        f"Birleşik Otopilot {'açıldı (SoC-Priority, Oto-BESS, Termal Koruma ve AI Ajan aktif)' if enable else 'kapatıldı (Gölge moduna geçildi)'}."
        if tr
        else f"Unified Autopilot {'enabled (SoC-Priority, Auto-BESS, Thermal Guard & AI Auto)' if enable else 'disabled (switched to Shadow)'}."
    )
    return msg, facts, ["/api/agent/autonomy", "/api/agent/status"]


def localise_answer(intent: str, facts: dict[str, Any], english_body: str) -> str:
    """Format key copilot answers in concise natural Turkish when asked in Turkish."""
    if intent == "plan":
        s = facts.get("summary") or {}
        if not s.get("evs_planned"):
            return "Şu anda şarj ihtiyacı olan bağlı araç yok; bir araç bağlandığında en ucuz EPDK dilimlerine göre planlarım (0 TL)."
        tail = "Tüm araçlar hedef SoC'ye ulaşıyor." if s.get("all_feasible") else "Bazı araçlar mevcut boşlukta hedefe yetişemeyebilir; SoC-Priority erken kalkana öncelik verir."
        return (
            f"Maliyet odaklı plan: {s['evs_planned']} araç, {_n(s['planned_cost_tl']):.2f} TL planlı maliyet "
            f"(hemen şarjda {_n(s['asap_cost_tl']):.2f} TL, %{_n(s['savings_pct']):.1f} tasarruf, "
            f"pik {_n(s['peak_planned_total_a']):.1f} A). {tail}"
        )
    if intent == "status":
        return (
            f"Ana besleyici {facts.get('feeder_limit_a', 99):.1f} A sınırında {facts.get('managed_total_a', 0):.1f} A çekiyor; "
            f"{facts.get('headroom_a', 0):.1f} A boşluk var ({facts.get('connected_evses', 0)} araç bağlı, ajan modu: {facts.get('agent_mode', 'shadow')})."
        )
    if intent == "cost":
        return (
            f"EPDK tarife kademesi '{facts.get('tariff_tier', 'standard')}' ({_n(facts.get('tariff_rate_per_kwh', 3.2)):.2f} TL/kWh). "
            f"Bugün {_n(facts.get('total_energy_kwh', 0)):.2f} kWh enerji sağlandı ve {_n(facts.get('estimated_cost_saved_tl', 0)):.2f} TL tasarruf edildi."
        )
    if intent == "safety":
        return (
            f"Güvenlik sınırı: {_n(facts.get('feeder_limit_a', 100)):.1f} A ana şalter, "
            f"ajan tavanı <= {_n(facts.get('agent_hard_cap_a', 99)):.1f} A "
            f"(etkin limit {_n(facts.get('effective_limit_a', 99)):.1f} A) "
            "ve her EVSE IEC 61851-1 6–32 A aralığında kilitlidir."
        )
    if intent == "bess":
        return (
            f"BESS doluluk %{_n(facts.get('bess_soc_pct', 0)):.0f}, deşarj {_n(facts.get('bess_discharge_a', 0)):.1f} A "
            f"(Oto-BESS {'açık' if facts.get('auto_bess_enabled') else 'kapalı'}), güneş PV {_n(facts.get('solar_generation_a', 0)):.1f} A."
        )
    if intent == "offline":
        off = facts.get("offline_evses") or []
        return "Tüm şarj cihazları çevrimiçi." if not off else f"Çevrimdışı cihaz(lar): {', '.join(off)}. Yumuşak OCPP sıfırlaması önerilir."
    if intent == "forecast":
        return (
            f"5 dakikalık tahmin {_n(facts.get('predicted_base_5m_a', 0)):.1f} A baz yük ve '{facts.get('congestion_risk', 'low')}' sıkışıklık riski öngörüyor."
        )
    if intent == "evse" and facts.get("evse_id"):
        return (
            f"{facts['evse_id']}: durum {facts.get('status')}, %{_n(facts.get('soc_pct', 0)):.0f} SoC, "
            f"limit {_n(facts.get('allocated_limit_a', 0)):.1f} A, akım {_n(facts.get('current_a', 0)):.1f} A ({_n(facts.get('power_kw', 0)):.1f} kW)."
        )
    if intent == "action" and isinstance(facts.get("simulation"), dict):
        sim = facts["simulation"]
        after = sim.get("after") if isinstance(sim.get("after"), dict) else {}
        scenario = sim.get("scenario") if isinstance(sim.get("scenario"), dict) else {}
        cap_a = _n(scenario.get("cap_a", 0))
        total_a = _n(after.get("total_a", 0))
        headroom_a = _n(after.get("headroom_a", 0))
        verdict = str(sim.get("verdict", ""))
        return (
            f"{cap_a:.1f} A filo limiti simülasyonu: toplam {total_a:.1f} A, "
            f"boşluk {headroom_a:.1f} A, sonuç '{verdict}'."
        )
    if intent == "help":
        return "Boşluk durumu, maliyet, güvenlik sınırları, tahmin, tekil şarj cihazı, BESS, gece planı veya 'planı uygula / otopilotu aç' gibi komutlar sorabilirsiniz."
    return english_body
