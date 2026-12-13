/**
 * Browser-side mirror of `backend/agent_copilot.py` so the static GitHub Pages demo answers
 * the same natural-language operator questions with the same determinism (no network, no LLM).
 */
(function () {
  const ACTION = ["cap", "limit", "throttle", "sınırla", "sinirla"];
  const COST = ["cost", "tariff", "price", "saving", "kwh", "maliyet", "tarife", "tasarruf"];
  const SAFETY = ["safe", "safety", "breaker", "envelope", "margin", "güvenlik", "sigorta"];
  const FORECAST = ["forecast", "predict", "next", "soon", "tahmin", "öngörü", "ongoru", "risk"];
  const PLAN = ["plan", "schedule", "when should", "overnight", "tonight", "program", "zamanla", "planı", "plani", "gece boyu"];
  const BESS = ["bess", "battery", "batarya", "storage", "solar", "güneş", "gunes"];
  const OFFLINE = ["offline", "online", "lwt", "disconnected", "heartbeat", "kopuk", "çevrimdışı", "cevrimdisi"];
  const EXPLAIN = ["why", "explain", "reason", "neden", "açıkla", "acikla", "gerekçe", "gerekce"];
  const HELP = ["help", "what can you", "yardım", "yardim", "komut"];
  const APPLY = ["apply", "do it", "go ahead", "execute", "uygula", "onayla", "kabul et", "hemen yap"];
  const DISMISS = ["dismiss", "ignore", "skip it", "yok say", "gerek yok", "vazgeç", "vazgec"];
  const STATUS = ["headroom", "status", "durum", "how much", "current load", "yük", "yuk", "total"];

  // Mirrors INTENT_PRIORS in backend/agent_intent.py: the prior only breaks ties.
  const PRIORS = { apply: 0.6, dismiss: 0.55, evse: 0.5, action: 0.45, explain: 0.4, plan: 0.35, cost: 0.3, forecast: 0.25, offline: 0.22, bess: 0.2, safety: 0.18, help: 0.15, status: 0.1 };
  const KEYWORDS = { apply: APPLY, dismiss: DISMISS, action: ACTION, evse: ["evse", "charger", "şarj cihaz"], explain: EXPLAIN, plan: PLAN, cost: COST, forecast: FORECAST, offline: OFFLINE, bess: BESS, safety: SAFETY, help: HELP, status: STATUS };

  const SUGGESTED = [
    "How much headroom do we have right now?",
    "Why is the agent recommending this?",
    "What is the cost so far today?",
    "What happens if I cap the feeder at 70 A?",
    "How is evse-2 doing?",
    "When is the next congestion risk?",
    "When should the EVs charge overnight?",
    "Are all chargers online?",
    "Show me the safety limits.",
  ];

  const hit = (text, words) => words.some((w) => text.includes(w));
  // Turkish words like 'limitleri' contain 'tl', so match the currency by word.
  const mentionsCost = (text) => hit(text, COST) || /(?:^|\W)tl(?:$|\W)/.test(text);
  const round = (v, d = 1) => Number(Number(v).toFixed(d));
  const num = (v, d = 1) => (Number.isFinite(Number(v)) ? round(v, d) : 0);

  function ampsOf(text) {
    const m = text.match(/(\d+(?:\.\d+)?)\s*(?:a\b|amp|amper)/);
    return m ? Number(m[1]) : null;
  }

  function evseOf(text) {
    const m = text.match(/evse[\s-]?(\d+)/) || text.match(/(?:charger|şarj|sarj)\s*#?\s*(\d+)/);
    return m ? `evse-${Number(m[1])}` : null;
  }

  function top(state) {
    return (state.agentInsights || [])[0] || null;
  }

  function netBase(state) {
    const v2g = (state.evses || []).reduce(
      (s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0),
      0
    );
    return Math.max(0, Number(state.baseLoadA || 0) - Number(state.solarA || 0) - Number(state.bessA || 0) - v2g);
  }

  function statusAnswer(state) {
    const rules = window.GridBalanceAgentRules;
    const eff = state.agentCapA != null ? Math.min(rules.naturalLimit(state), state.agentCapA) : rules.naturalLimit(state);
    const load = netBase(state) + (state.evses || []).reduce((s, e) => s + Number(e.current_a || 0), 0);
    const headroom = Math.max(0, eff - 1.0 - load);
    const connected = (state.evses || []).filter((e) => e.connected_vehicle).length;
    const t = top(state);
    return {
      answer:
        `Feeder is drawing ${round(load)} A of a ${round(eff)} A envelope with ${round(headroom)} A headroom ` +
        `(${connected}/${(state.evses || []).length} EVs connected, tariff ${state.tariffTier || "standard"}). ` +
        (t ? `Agent: ${t.title}.` : "Agent has not assessed the feeder yet."),
      facts: { feeder_limit_a: round(eff), managed_total_a: round(load), headroom_a: round(headroom), connected_evses: connected, agent_mode: state.agentMode, agent_cap_a: state.agentCapA },
    };
  }

  function explainAnswer(state) {
    const t = top(state);
    if (!t) return { answer: "The agent has not produced a recommendation yet — run an analysis cycle.", facts: {} };
    const evidence = Object.entries(t.evidence || {}).slice(0, 4).map(([k, v]) => `${k}=${v}`).join(", ") || "telemetry";
    const memory = t.memory || {};
    const history = memory.samples
      ? ` It has ${memory.samples} recorded outcome(s) with a ${Math.round((memory.success_rate || 0) * 100)}% success rate.`
      : " It has no outcome history yet, so confidence is the static rule prior.";
    return {
      answer:
        `${t.title} — ${t.rationale} Evidence: ${evidence}. Confidence ${Math.round((t.confidence || 0) * 100)}% ` +
        `(static ${Math.round((t.base_confidence || t.confidence || 0) * 100)}%).${history}` +
        (t.action ? ` Proposed action: ${t.action.label}.` : ""),
      facts: { insight_id: t.id, has_action: Boolean(t.action), confidence: t.confidence, evidence: t.evidence || {} },
    };
  }

  function costAnswer(state) {
    return {
      answer:
        `EPDK tariff tier is '${state.tariffTier || "standard"}' at ${num(state.tariffRate || 3.2, 2)} TL/kWh. ` +
        `The site has delivered ${num(state.energyKwh, 2)} kWh and avoided ${num(state.costSavedTl, 2)} TL of peak energy so far.`,
      facts: { tariff_tier: state.tariffTier, tariff_rate_per_kwh: state.tariffRate, total_energy_kwh: state.energyKwh, estimated_cost_saved_tl: state.costSavedTl },
    };
  }

  function safetyAnswer(state) {
    const rules = window.GridBalanceAgentRules;
    const eff = rules.naturalLimit(state);
    return {
      answer:
        `Hard envelope: 100 A breaker, the agent may never exceed 99 A, and thermal/sag derating currently allows ` +
        `${round(eff)} A. Every EVSE is clamped to IEC 61851-1 6–32 A. Live diagnostic: transformer ${num(state.tempC)} °C, ` +
        `voltage ${num(state.voltageV)} V.`,
      facts: { feeder_limit_a: 100, agent_hard_cap_a: 99, effective_limit_a: round(eff), evse_bounds_a: [6, 32] },
    };
  }

  function forecastAnswer(state) {
    const base = netBase(state);
    const eff = window.GridBalanceAgentRules.naturalLimit(state);
    const headroom = Math.max(0, eff - 1.0 - base);
    const risk = headroom < 18 ? "high" : headroom < 36 ? "medium" : "low";
    return {
      answer: `Five-minute forecaster projects ${round(base)} A of base load with '${risk}' congestion risk.` +
        (risk === "high" ? " The agent will reserve a fleet cap before the surge lands." : ""),
      facts: { predicted_base_5m_a: round(base), congestion_risk: risk },
    };
  }

  function planAnswer(state) {
    const AI = window.GridBalanceAI;
    if (!AI || !AI.buildPlan) return { answer: "The AI planner is unavailable in this bundle.", facts: {} };
    const rules = window.GridBalanceAgentRules;
    const datasetHour = state.datasetHour && state.datasetHour.includes(":")
      ? Number(state.datasetHour.split(":")[0]) + Number(state.datasetHour.split(":")[1]) / 60
      : new Date().getHours() + new Date().getMinutes() / 60;
    const plan = AI.buildPlan({
      evses: state.evses || [],
      nowHour: datasetHour,
      currentGrossA: Number(state.baseLoadA || 0),
      feederLimitA: rules ? rules.naturalLimit(state) : Number(state.feederLimitA || 100),
      marginA: 1.0,
    });
    const s = plan.summary;
    const facts = { summary: s, now_hour: plan.now_hour, evses: plan.evses };
    if (!s.evs_planned) {
      return {
        answer: "No connected vehicle needs more energy right now, so there is nothing to schedule. Plug a vehicle in and I will spread its charging over the cheapest EPDK windows.",
        facts,
      };
    }
    return {
      answer:
        `Cost-aware plan: ${s.evs_planned} vehicle(s), ${num(s.planned_cost_tl, 2)} TL planned against ` +
        `${num(s.asap_cost_tl, 2)} TL if they charge immediately (${num(s.savings_pct)}% saving, planned peak ` +
        `${num(s.peak_planned_total_a)} A). ` +
        (s.all_feasible
          ? "Every vehicle reaches its target SoC before departure inside the forecast headroom."
          : "Some vehicles cannot reach target SoC before departure at the current headroom; SoC-Priority serves the earliest departures first."),
      facts,
    };
  }

  function evseAnswer(state, id) {
    const evse = (state.evses || []).find((e) => e.evse_id === id);
    if (!evse) {
      return { answer: `I could not find '${id}'. Known chargers: ${(state.evses || []).map((e) => e.evse_id).join(", ")}.`, facts: {} };
    }
    return {
      answer:
        `${id}: status ${evse.status}, ${round(evse.soc_pct, 0)}% SoC (target ${round(evse.target_soc_pct || 80, 0)}%), ` +
        `limit ${num(evse.allocated_limit_a)} A, drawing ${num(evse.current_a)} A at ${num(evse.power_kw, 1)} kW, ` +
        `${evse.phases}-phase on ${evse.assigned_phase}.`,
      facts: evse,
    };
  }

  function bessAnswer(state) {
    return {
      answer:
        `BESS is at ${round(state.bessSoc, 0)}% SoC, discharging ${num(state.bessA)} A ` +
        `(Auto-BESS ${state.autoBessEnabled ? "on" : "off"}). Solar PV is contributing ${num(state.solarA)} A and net ` +
        `base load is ${round(netBase(state))} A.`,
      facts: { bess_soc_pct: round(state.bessSoc, 0), bess_discharge_a: num(state.bessA), auto_bess_enabled: state.autoBessEnabled },
    };
  }

  function offlineAnswer(state) {
    const offline = (state.evses || []).filter((e) => e.status === "offline").map((e) => e.evse_id);
    if (!offline.length) return { answer: "All chargers are online and heartbeating.", facts: { offline_evses: [] } };
    return {
      answer:
        `Offline: ${offline.join(", ")}. MQTT LWT releases their reservation in < 0.5 s and the 6 s watchdog flips them ` +
        `to OFFLINE; a soft OCPP reset is the recommended recovery.`,
      facts: { offline_evses: offline },
    };
  }

  function actionAnswer(state, text) {
    const cap = ampsOf(text);
    if (cap == null) {
      return { answer: "Tell me the amperage, e.g. 'cap the feeder at 70 A'. I will simulate it inside the IEC envelope first.", facts: {} };
    }
    const sim = window.GridBalanceAgentRules.simulatePlan(state, { cap_a: cap });
    return {
      answer:
        `Simulated a ${num(sim.scenario.cap_a)} A fleet cap: feeder total ${num(sim.after.total_a)} A, headroom ` +
        `${num(sim.after.headroom_a)} A, verdict '${sim.verdict}'. ` +
        (sim.feasible ? "Apply it from the insight card to enforce it." : "That exceeds the envelope, so the guardrail would reject it."),
      facts: { simulation: sim },
    };
  }

  let defaultSession = null;

  function newSession() {
    return { turns: 0, lastIntent: null, lastCap: null, lastEvse: null };
  }

  function resetSession() {
    defaultSession = newSession();
    return defaultSession;
  }

  function scoreIntents(text, session) {
    const amps = ampsOf(text);
    const evse = evseOf(text);
    const scores = {};
    Object.entries(KEYWORDS).forEach(([intent, words]) => {
      scores[intent] = words.reduce((sum, w) => sum + (hit(text, [w]) ? 0.6 + Math.min(1, w.length / 20) : 0), 0);
    });
    if (amps != null) {
      scores.action += 1.6;
      scores.apply += 0.2;
    }
    if (evse) {
      scores.evse += 1.6;
      scores.action += 0.3;
    }
    if (mentionsCost(text)) scores.cost += 0.4;

    const followUp = text.split(/\s+/).filter(Boolean).length <= 5;
    const previous = (session && session.lastIntent) || null;
    if (followUp && previous) {
      if (scores[previous] != null) scores[previous] += 1.0;
      if (previous === "action" && amps != null) scores.action += 1.5;
      if (previous === "evse" && !evse) scores.evse += 0.8;
      if (previous === "apply" || previous === "dismiss") scores[previous] += 0.5;
    }
    return scores;
  }

  function classify(text, session) {
    const scores = scoreIntents(text, session);
    let best = "status";
    Object.keys(scores).forEach((intent) => {
      const better = scores[intent] > scores[best] || (scores[intent] === scores[best] && (PRIORS[intent] || 0) > (PRIORS[best] || 0));
      if (better) best = intent;
    });
    if (scores[best] <= 0) best = "status";
    const sorted = Object.values(scores).sort((a, b) => b - a);
    const margin = sorted[1] ? (sorted[0] - sorted[1]) / Math.max(1, sorted[0]) : 1;
    return { intent: best, confidence: Math.min(0.97, 0.78 + 0.18 * Math.max(0, margin)) };
  }

  function applyAnswer(state, session) {
    const t = top(state);
    if (!t || !t.action) {
      return { answer: "There is no executable recommendation right now, so nothing can be applied.", facts: { applied: false } };
    }
    return {
      answer:
        `Ready to apply '${t.action.label}' for insight ${t.id} (confidence ${Math.round((t.confidence || 0) * 100)}%). ` +
        "This static demo is read-only: use the insight card's Apply button to enforce it.",
      facts: { insight_id: t.id, action: t.action.label, action_kind: t.action.kind, applied: false, requires_confirmation: true },
    };
  }

  function dismissAnswer(state, session) {
    const t = top(state);
    if (!t) return { answer: "There is no active recommendation to dismiss.", facts: { dismissed: false } };
    return {
      answer:
        `Dismissing ${t.id} teaches the agent to trust that rule less. ` +
        "This static demo is read-only, so the dismissal is not recorded.",
      facts: { insight_id: t.id, dismissed: false, requires_confirmation: true },
    };
  }

  function answer(state, question, session) {
    const text = String(question || "").toLowerCase().trim().replace(/\s+/g, " ");
    if (!defaultSession) defaultSession = newSession();
    const memory = session || defaultSession;
    const decision = text ? classify(text, memory) : { intent: "help", confidence: 0.9 };
    let intent = decision.intent;
    let body;
    if (!text) {
      body = { answer: "I can explain any recommendation, simulate a fleet cap, report cost/safety/forecast state, and inspect a single charger.", facts: {} };
    } else {
      if (intent === "apply") body = applyAnswer(state, memory);
      else if (intent === "dismiss") body = dismissAnswer(state, memory);
      else if (intent === "evse") body = evseAnswer(state, evseOf(text) || memory.lastEvse || "evse-1");
      else if (intent === "action") body = actionAnswer(state, text);
      else if (intent === "explain") body = explainAnswer(state);
      else if (intent === "plan") body = planAnswer(state);
      else if (intent === "cost") body = costAnswer(state);
      else if (intent === "forecast") body = forecastAnswer(state);
      else if (intent === "offline") body = offlineAnswer(state);
      else if (intent === "bess") body = bessAnswer(state);
      else if (intent === "safety") body = safetyAnswer(state);
      else if (intent === "help") body = { answer: "Ask me about headroom, cost, safety limits, forecast, a specific EVSE, the BESS, or simulate a fleet cap.", facts: {} };
      else body = statusAnswer(state);
    }
    memory.turns += 1;
    memory.lastIntent = intent;
    const amps = ampsOf(text);
    if (amps != null) memory.lastCap = amps;
    const evse = evseOf(text);
    if (evse) memory.lastEvse = evse;
    return {
      question,
      intent,
      answer: body.answer,
      polished: null,
      facts: body.facts || {},
      sources: ["/api/agent/status"],
      confidence: decision.confidence,
      requires_confirmation: Boolean((body.facts || {}).requires_confirmation),
      session: { turns: memory.turns, last_intent: memory.lastIntent, last_cap_a: memory.lastCap, last_evse_id: memory.lastEvse },
      suggestions: SUGGESTED,
      llm: false,
    };
  }

  window.GridBalanceAgentCopilot = { answer, newSession, resetSession, SUGGESTED_QUESTIONS: SUGGESTED };
})();
