/**
 * Static GitHub Pages parity for the AI Ops Agent REST surface.
 * `backend/routers/agent.py` is mirrored here so the browser demo can switch autonomy,
 * run a reasoning cycle, apply guardrailed actions, and inspect the decision log.
 */
(function () {
  const MODES = ["off", "shadow", "auto"];

  function logDecision(demoState, kind, message) {
    demoState.agentLog = [{ timestamp: new Date().toISOString(), kind, message }, ...(demoState.agentLog || [])].slice(0, 50);
  }

  function apply(demoState, insightId, hooks) {
    const insight = (demoState.agentInsights || []).find((i) => i.id === insightId);
    if (!insight || !insight.action) return { applied: false, reason: `Unknown insight '${insightId}'.` };
    demoState._agentBefore = feederMetrics(demoState);
    const { kind, params, label } = insight.action;

    if (kind === "set_fleet_cap") {
      const rules = window.GridBalanceAgentRules;
      const natural = rules && typeof rules.naturalLimit === "function" ? rules.naturalLimit(demoState) : Number(demoState.feederLimitA || 100);
      const ceiling = Math.min(99, natural);
      const requested = Number(params.cap_a || ceiling);
      demoState.agentCapA = Math.max(6, Math.min(ceiling, Number.isFinite(requested) ? requested : ceiling));
    }
    else if (kind === "clear_fleet_cap") demoState.agentCapA = null;
    else if (kind === "set_bess_discharge") demoState.bessA = Math.max(0, Math.min(20, Number(params.amps || 15)));
    else if (kind === "enable_auto_bess") demoState.autoBessEnabled = Boolean(params.enabled);
    else if (kind === "enable_auto_thermal") demoState.autoThermalEnabled = Boolean(params.enabled);
    else if (kind === "rebalance_phases") {
      const phases = ["L1", "L2", "L3"];
      let idx = 0;
      demoState.evses.forEach((e) => {
        if (e.phases === 1) {
          e.assigned_phase = phases[idx % 3];
          idx += 1;
        }
      });
    } else if (kind === "set_mode") demoState.mode = String(params.mode || "soc_priority");
    else if (kind === "reset_evse") {
      const ev = demoState.evses.find((x) => x.evse_id === params.evse_id);
      if (!ev) return { applied: false, reason: `Unknown EVSE '${params.evse_id}'.` };
      ev.status = ev.connected_vehicle ? "charging" : "idle";
      demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: params.evse_id, action: "Reset", payload: { type: "Soft", healed_by: "ai-agent" } });
      demoState.ocppLog = demoState.ocppLog.slice(0, 25);
    } else {
      return { applied: false, reason: `Action '${kind}' is not in the agent whitelist.` };
    }

    if (hooks && typeof hooks.addAlert === "function") hooks.addAlert("info", "ai-agent", `AI Ops Agent applied: ${label}.`);
    logDecision(demoState, "action", label);
    recordOutcome(demoState, insight, hooks);
    return { applied: true, insight_id: insightId, action: label };
  }

  function feederMetrics(state) {
    const rules = window.GridBalanceAgentRules;
    const v2g = (state.evses || []).reduce(
      (s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0),
      0
    );
    const net = Math.max(0, Number(state.baseLoadA || 0) - Number(state.solarA || 0) - Number(state.bessA || 0) - v2g);
    const natural = rules ? rules.naturalLimit(state) : Number(state.feederLimitA || 100);
    const eff = state.agentCapA != null ? Math.min(natural, state.agentCapA) : natural;
    const ev = (state.evses || []).reduce((s, e) => s + Number(e.current_a || 0), 0);
    const total = net + ev;
    const margin = state.safetyMarginA != null ? Number(state.safetyMarginA) : 1.0;
    return { headroom: Math.max(0, eff - margin - total), total, effective: eff, exceeded: total > eff - margin + 0.05 };
  }

  function recordOutcome(state, insight, hooks) {
    if (!state.agentOutcomes) state.agentOutcomes = [];
    const after = feederMetrics(state);
    const before = state._agentBefore || after;
    const success =
      !after.exceeded && after.headroom + Math.max(0, before.effective - after.effective) >= before.headroom - 0.1;
    state.agentOutcomes.unshift({
      timestamp: new Date().toISOString(),
      insight_id: insight.id,
      action_kind: insight.action.kind,
      severity: insight.severity,
      confidence: insight.confidence,
      headroom_before_a: Number(before.headroom.toFixed(2)),
      headroom_after_a: Number(after.headroom.toFixed(2)),
      success,
    });
    state.agentOutcomes = state.agentOutcomes.slice(0, 100);
    logDecision(state, "outcome", `${insight.id} ${success ? "improved" : "underperformed"} the feeder state.`);
  }

  function memoryStats(state) {
    const stats = {};
    (state.agentOutcomes || []).forEach((o) => {
      const bucket = stats[o.insight_id] || { samples: 0, successes: 0 };
      bucket.samples += 1;
      if (o.success) bucket.successes += 1;
      stats[o.insight_id] = bucket;
    });
    return stats;
  }

  const AUTO_SAFE = new Set([
    "set_fleet_cap",
    "clear_fleet_cap",
    "set_bess_discharge",
    "enable_auto_bess",
    "enable_auto_thermal",
    "rebalance_phases",
    "set_mode",
  ]);

  function calibrate(state, insights) {
    const stats = memoryStats(state);
    insights.forEach((ins) => {
      const bucket = stats[ins.id];
      ins.base_confidence = ins.confidence;
      if (bucket && bucket.samples) {
        ins.confidence = Number(((bucket.successes + 4 * ins.confidence) / (bucket.samples + 4)).toFixed(2));
        ins.memory = {
          samples: bucket.samples,
          success_rate: Number((bucket.successes / bucket.samples).toFixed(3)),
          trusted: bucket.samples >= 3,
        };
        ins.auto_ok = Boolean(
          ins.action &&
            AUTO_SAFE.has(ins.action.kind) &&
            ins.confidence >= 0.8 &&
            (ins.severity === "critical" || ins.severity === "warning")
        );
      } else {
        ins.memory = { samples: 0, success_rate: null, trusted: false };
      }
    });
    return insights;
  }

  function memoryPayload(state) {
    const stats = memoryStats(state);
    const rules = Object.keys(stats).map((id) => ({
      rule_id: id,
      samples: stats[id].samples,
      successes: stats[id].successes,
      success_rate: Number((stats[id].successes / stats[id].samples).toFixed(3)),
      trusted: stats[id].samples >= 3,
    }));
    rules.sort((a, b) => b.samples - a.samples || a.rule_id.localeCompare(b.rule_id));
    const total = rules.reduce((s, r) => s + r.samples, 0);
    const wins = rules.reduce((s, r) => s + r.successes, 0);
    return {
      prior_strength: 4,
      min_samples_for_trust: 3,
      total_outcomes: total,
      overall_success_rate: total ? Number((wins / total).toFixed(3)) : null,
      rules,
      recent: (state.agentOutcomes || []).slice(0, 10),
    };
  }

  function memorySummaryPayload(state) {
    const { recent, ...summary } = memoryPayload(state);
    return summary;
  }

  function json(payload, status = 200) {
    return new Response(JSON.stringify(payload), { status });
  }

  function handle(url, opts, body, demoState, hooks) {
    if (typeof url !== "string" || !url.startsWith("/api/agent/")) return null;

    if (url === "/api/agent/status") {
      const insights = demoState.agentInsights || [];
      const top = insights[0];
      return json({
        mode: demoState.agentMode || "shadow",
        narrative: demoState.agentNarrative || "Agent idle — awaiting first control cycle.",
        last_run: new Date().toISOString(),
        insight_count: insights.filter((i) => i.severity !== "ok").length,
        apply_count: (demoState.agentLog || []).filter((l) => l.kind === "action").length,
        fleet_cap_a: demoState.agentCapA,
        feeder_limit_a: demoState.feederLimitA || 100,
        effective_feeder_limit_a: demoState.effectiveFeederLimitA || demoState.feederLimitA || 100,
        managed_total_a: demoState.managedTotalA || 0,
        headroom_a: Number(Math.max(0, (demoState.feederLimitA || 100) - (demoState.managedTotalA || 0)).toFixed(2)),
        mqtt_connected: true,
        voltage_v: demoState.voltageV || 400,
        transformer_temp_c: demoState.tempC || 45,
        bess_soc_pct: Number((demoState.bessSoc || 80).toFixed(1)),
        solar_generation_a: Number((demoState.solarA || 0).toFixed(2)),
        v2g_total_a: Number((demoState.evses || []).reduce((s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0), 0).toFixed(2)),
        active_scenario: demoState.activeScenario || "custom",
        dataset_hour: demoState.datasetHour || null,
        guardrails: { evse_min_a: 6, evse_max_a: 32, feeder_hard_cap_a: 99, bess_max_discharge_a: 20, auto_confidence_floor: 0.8 },
        insights: insights.slice(0, 6),
        log: (demoState.agentLog || []).slice(0, 10),
        llm_narration: false,
        site_id: demoState.activeSiteId || "site1",
        near_misses: [],
        narration: { status: "disabled", cached: false, latency_ms: null, rejected: 0 },
        memory: memorySummaryPayload(demoState),
        suggested_questions: window.GridBalanceAgentCopilot
          ? window.GridBalanceAgentCopilot.SUGGESTED_QUESTIONS
          : [],
      });
    }

    if (url === "/api/agent/run") {
      if (hooks && typeof hooks.stepDemo === "function") hooks.stepDemo();
      let executed = null;
      if (demoState.agentMode === "auto") {
        const target = (demoState.agentInsights || []).find((i) => i.auto_ok);
        if (target) executed = apply(demoState, target.id, hooks);
      }
      logDecision(demoState, "assess", `Assessed ${(demoState.agentInsights || []).length} insight(s).`);
      return json({
        insights: demoState.agentInsights || [],
        narrative: demoState.agentNarrative,
        mode: demoState.agentMode || "shadow",
        fleet_cap_a: demoState.agentCapA,
        effective_feeder_limit_a: H.demoNaturalLimit(demoState),
        managed_total_a: Number(demoState.managedTotalA || 0),
        headroom_a: Number(Math.max(0, (demoState.feederLimitA || 100) - (demoState.managedTotalA || 0)).toFixed(2)),
        active_scenario: demoState.activeScenario || "custom",
        dataset_hour: demoState.datasetHour || null,
        executed,
      });
    }

    if (url === "/api/agent/apply") {
      const result = apply(demoState, body.insight_id, hooks);
      return result.applied ? json(result) : json({ detail: result.reason }, 400);
    }

    if (url === "/api/agent/dismiss") {
      const insight = (demoState.agentInsights || []).find((i) => i.id === body.insight_id);
      if (!insight) return json({ detail: "Unknown insight id." }, 400);
      const metrics = feederMetrics(demoState);
      if (!demoState.agentOutcomes) demoState.agentOutcomes = [];
      demoState.agentOutcomes.unshift({
        timestamp: new Date().toISOString(),
        insight_id: insight.id,
        action_kind: insight.action ? insight.action.kind : "none",
        severity: insight.severity,
        confidence: insight.confidence,
        headroom_before_a: Number(metrics.headroom.toFixed(2)),
        headroom_after_a: Number(metrics.headroom.toFixed(2)),
        success: false,
      });
      demoState.agentOutcomes = demoState.agentOutcomes.slice(0, 100);
      logDecision(demoState, "dismiss", `${insight.id} dismissed by the operator.`);
      return json({ dismissed: true, insight_id: insight.id, operator: "demo-admin", memory: memorySummaryPayload(demoState) });
    }

    if (url === "/api/agent/autonomy") {
      const mode = String(body.mode || "shadow").toLowerCase();
      if (!MODES.includes(mode)) return json({ detail: "mode must be off|shadow|auto" }, 400);
      demoState.agentMode = mode;
      logDecision(demoState, "mode", `Autonomy mode set to '${mode}'.`);
      if (hooks && typeof hooks.addAlert === "function") hooks.addAlert("info", "ai-agent", `Autonomy mode set to '${mode}'.`);
      return json({ mode, status: "ok" });
    }

    if (url === "/api/agent/cap") {
      if (body.cap_a === null || body.cap_a === undefined) {
        demoState.agentCapA = null;
        demoState.adminOverride = false;
      } else {
        const rules = window.GridBalanceAgentRules;
        const natural = rules && typeof rules.naturalLimit === "function" ? rules.naturalLimit(demoState) : Number(demoState.feederLimitA || 100);
        const ceiling = Math.min(99, natural);
        const requested = Number(body.cap_a);
        demoState.agentCapA = Math.max(6, Math.min(ceiling, Number.isFinite(requested) ? requested : ceiling));
        demoState.adminOverride = true;
      }
      return json({ fleet_cap_a: demoState.agentCapA, admin_override: Boolean(demoState.adminOverride), evse_bounds_a: [6, 32], effective_feeder_limit_a: H.demoNaturalLimit(demoState), managed_total_a: Number(demoState.managedTotalA || 0), headroom_a: Number(Math.max(0, (demoState.feederLimitA || 100) - (demoState.managedTotalA || 0)).toFixed(2)) });
    }

    if (url.startsWith("/api/agent/override")) {
      const active = url.includes("active=false") ? false : url.includes("active=true") ? true : !demoState.adminOverride;
      demoState.adminOverride = active;
      if (!active) demoState.agentCapA = null;
      logDecision(demoState, "mode", active ? "Admin override active — final say stays with operator." : "Control returned to 100% AI Autopilot.");
      if (hooks && typeof hooks.addAlert === "function") hooks.addAlert("info", "ai-agent", active ? "Admin override active — AI preserves operator decisions." : "Admin override released — 100% control returned to AI Autopilot.");
      return json({ admin_override: demoState.adminOverride, fleet_cap_a: demoState.agentCapA });
    }

    if (url === "/api/agent/whatif") {
      const rules = window.GridBalanceAgentRules;
      if (!rules) return json({ detail: "Rules engine unavailable." }, 500);
      return json(rules.simulatePlan(demoState, body || {}));
    }

    if (url === "/api/agent/ask") {
      const copilot = window.GridBalanceAgentCopilot;
      if (!copilot) return json({ detail: "Copilot unavailable." }, 500);
      return json(copilot.answer(demoState, String((body || {}).question || ""), null, { allowActions: Boolean((body || {}).allow_actions), hooks }));
    }

    if (url === "/api/agent/memory") {
      if (opts.method === "DELETE") {
        const removed = (demoState.agentOutcomes || []).length;
        demoState.agentOutcomes = [];
        return json({ cleared: true, removed });
      }
      return json(memoryPayload(demoState));
    }

    if (url === "/api/agent/log") {
      if (opts.method === "DELETE") {
        demoState.agentLog = [];
        return json({ cleared: true });
      }
      return json({ mode: demoState.agentMode || "shadow", count: (demoState.agentLog || []).length, log: (demoState.agentLog || []).slice(0, 25) });
    }

    return null;
  }

  const AUTO_COOLDOWN_MS = 300000;

  function tickAuto(demoState, aiPlan, hooks) {
    if ((demoState.agentMode || "shadow") !== "auto") return null;
    if (!demoState._autoAppliedAt) demoState._autoAppliedAt = {};
    const now = Date.now();
    let healed = null;
    const ordered = [...(demoState.agentInsights || [])].sort((a, b) => (a.action?.kind === "reset_evse" ? -1 : 0) - (b.action?.kind === "reset_evse" ? -1 : 0));
    for (const ins of ordered) {
      if (!ins.auto_ok || !ins.action) continue;
      const key = JSON.stringify(ins.action);
      const cooldownMs = ins.action.kind === "reset_evse" ? 4000 : AUTO_COOLDOWN_MS;
      if (demoState._autoAppliedAt[key] && now - demoState._autoAppliedAt[key] < cooldownMs) continue;
      const res = apply(demoState, ins.id, hooks);
      if (res && res.applied) {
        demoState._autoAppliedAt[key] = now;
        if (ins.action.kind === "reset_evse") { healed = res; continue; }
        return res;
      }
    }
    if (healed) return healed;
    const relV2g = (demoState.evses || []).find((e) => e.v2g_enabled && e.v2g_discharge_a > 0 && (demoState.tariffTier === "off_peak" || demoState.baseLoadA < 45 || e.soc_pct <= 35 || e.departure_minutes <= 90));
    if (relV2g && (!demoState._autoAppliedAt[`v2g_rel:${relV2g.evse_id}`] || now - demoState._autoAppliedAt[`v2g_rel:${relV2g.evse_id}`] >= AUTO_COOLDOWN_MS)) {
      demoState._agentBefore = feederMetrics(demoState);
      relV2g.v2g_enabled = false; relV2g.v2g_discharge_a = 0;
      demoState._autoAppliedAt[`v2g_rel:${relV2g.evse_id}`] = now;
      const lbl = `Release V2G on ${relV2g.evse_id}`;
      logDecision(demoState, "action", lbl);
      recordOutcome(demoState, { id: "R13-v2g-release", severity: "info", confidence: 0.85, action: { kind: "set_v2g", label: lbl } }, hooks);
      return { applied: true, insight_id: "R13-v2g-release", action: lbl };
    }
    const fm = feederMetrics(demoState);
    if ((demoState.tariffTier === "peak" || (demoState.baseLoadA >= 65 && fm.headroom < 24)) && !(demoState.evses || []).some((e) => e.v2g_enabled && e.v2g_discharge_a > 0)
        && (!demoState._autoAppliedAt["v2g_shave"] || now - demoState._autoAppliedAt["v2g_shave"] >= AUTO_COOLDOWN_MS)) {
      const donor = (demoState.evses || []).filter((e) => e.connected_vehicle && e.status !== "offline" && !e.v2g_enabled && e.soc_pct >= 65 && e.departure_minutes >= 180).sort((a, b) => b.soc_pct - a.soc_pct)[0];
      if (donor) {
        demoState._agentBefore = fm;
        donor.v2g_enabled = true; donor.v2g_discharge_a = 10.0;
        demoState._autoAppliedAt["v2g_shave"] = now;
        const lbl = `Peak-shave 10 A V2G via ${donor.evse_id}`;
        if (hooks && hooks.addAlert) hooks.addAlert("info", "ai-agent", `Autonomous V2G active: ${donor.evse_id} discharging 10 A.`);
        logDecision(demoState, "action", lbl);
        recordOutcome(demoState, { id: "R13-v2g-peak-shave", severity: "warning", confidence: 0.85, action: { kind: "set_v2g", label: lbl } }, hooks);
        return { applied: true, insight_id: "R13-v2g-peak-shave", action: lbl };
      }
    }
    const lastPlan = demoState._autoAppliedAt["auto:ai_schedule"];
    const sum = aiPlan && aiPlan.summary;
    if (sum && sum.evs_planned > 0 && sum.all_feasible && sum.savings_pct >= 15 && demoState.tariffTier !== "off_peak"
        && (!lastPlan || now - lastPlan >= AUTO_COOLDOWN_MS) && window.GridBalanceAI) {
      const res = window.GridBalanceAI.applyDemoPlan(demoState, aiPlan, (hooks && hooks.addAlert) || (() => {}));
      if (res && res.applied) {
        demoState._agentBefore = feederMetrics(demoState);
        demoState._autoAppliedAt["auto:ai_schedule"] = now;
        const lbl = `Sync AI schedule (${Number(sum.savings_pct).toFixed(1)}% save)`;
        logDecision(demoState, "action", lbl);
        recordOutcome(demoState, { id: "R12-plan-savings", severity: "info", confidence: 0.8, action: { kind: "apply_ai_schedule", label: lbl } }, hooks);
        return { applied: true, insight_id: "R12-plan-savings", action: lbl };
      }
    }
    return null;
  }

  window.GridBalanceAgentDemo = { handle, apply, tickAuto, logDecision, calibrate, memoryPayload, feederMetrics };
})();
