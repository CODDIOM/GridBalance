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
    const { kind, params, label } = insight.action;

    if (kind === "set_fleet_cap") demoState.agentCapA = Math.max(6, Math.min(99, Number(params.cap_a || 99)));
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
      demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: params.evse_id, action: "Reset", payload: { type: "Soft" } });
      demoState.ocppLog = demoState.ocppLog.slice(0, 25);
    } else {
      return { applied: false, reason: `Action '${kind}' is not in the agent whitelist.` };
    }

    if (hooks && typeof hooks.addAlert === "function") hooks.addAlert("info", "ai-agent", `AI Ops Agent applied: ${label}.`);
    logDecision(demoState, "action", label);
    return { applied: true, insight_id: insightId, action: label };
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
        guardrails: { evse_min_a: 6, evse_max_a: 32, feeder_hard_cap_a: 99, bess_max_discharge_a: 20, auto_confidence_floor: 0.8 },
        insights: insights.slice(0, 6),
        log: (demoState.agentLog || []).slice(0, 10),
        llm_narration: false,
        top_title: top ? top.title : null,
      });
    }

    if (url === "/api/agent/run") {
      if (hooks && typeof hooks.stepDemo === "function") hooks.stepDemo();
      if (demoState.agentMode === "auto") {
        const target = (demoState.agentInsights || []).find((i) => i.auto_ok);
        if (target) apply(demoState, target.id, hooks);
      }
      logDecision(demoState, "assess", `Assessed ${(demoState.agentInsights || []).length} insight(s).`);
      return json({
        insights: demoState.agentInsights || [],
        narrative: demoState.agentNarrative,
        mode: demoState.agentMode || "shadow",
        fleet_cap_a: demoState.agentCapA,
      });
    }

    if (url === "/api/agent/apply") {
      const result = apply(demoState, body.insight_id, hooks);
      return result.applied ? json(result) : json({ detail: result.reason }, 400);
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
      if (body.cap_a === null || body.cap_a === undefined) demoState.agentCapA = null;
      else demoState.agentCapA = Math.max(6, Math.min(99, Number(body.cap_a)));
      return json({ fleet_cap_a: demoState.agentCapA, evse_bounds_a: [6, 32] });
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

  window.GridBalanceAgentDemo = { handle, apply, logDecision };
})();
