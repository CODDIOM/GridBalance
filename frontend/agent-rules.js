/**
 * Browser-side mirror of `backend/ai_agent.py` reasoning rules so the static GitHub Pages
 * demo produces the same explainable AI Ops Agent insights as the FastAPI control core.
 */
(function () {
  const IEC_MIN_A = 6.0;
  const IEC_MAX_A = 32.0;
  const FEEDER_HARD_CAP_A = 99.0;
  const AUTO_CONFIDENCE_FLOOR = 0.8;
  const AUTO_SAFE = new Set([
    "set_fleet_cap",
    "clear_fleet_cap",
    "set_bess_discharge",
    "enable_auto_bess",
    "enable_auto_thermal",
    "rebalance_phases",
    "set_mode",
    "reset_evse",
  ]);
  const SEV_RANK = { critical: 0, warning: 1, info: 2, ok: 3 };

  const round = (v, d = 1) => Number(Number(v).toFixed(d));

  function insight(id, severity, title, rationale, confidence, action, evidence, impactA) {
    return {
      id,
      severity,
      title,
      rationale,
      confidence: round(Math.max(0, Math.min(1, confidence)), 2),
      action: action || null,
      evidence: evidence || {},
      impact_a: round(impactA || 0, 2),
      auto_ok: Boolean(
        action &&
          AUTO_SAFE.has(action.kind) &&
          confidence >= AUTO_CONFIDENCE_FLOOR &&
          (severity === "critical" || severity === "warning" || action.kind === "clear_fleet_cap" || action.kind === "enable_auto_bess")
      ),
      created_at: new Date().toISOString(),
    };
  }

  function computeAgentInsights(ctx) {
    const insights = [];
    const headroom = Number(ctx.headroom || 0);
    const risk = ctx.congestionRisk || "low";
    const predicted5m = Number(ctx.predictedBase5m != null ? ctx.predictedBase5m : ctx.netBase || 0);

    if (Number(ctx.voltageV) < 380.0) {
      const target = round(Math.min(ctx.effLimit, FEEDER_HARD_CAP_A), 1);
      insights.push(
        insight(
          "R1-voltage-sag",
          Number(ctx.voltageV) < 372 ? "critical" : "warning",
          `Grid voltage sag at ${round(ctx.voltageV, 1)} V`,
          `Measured ${round(ctx.voltageV, 1)} V is below the 380 V statutory floor. Holding the feeder at ${target} A protects EVSE rectifiers until voltage recovers.`,
          0.96,
          { kind: "set_fleet_cap", label: `Cap feeder at ${target} A`, params: { cap_a: target } },
          { voltage_v: round(ctx.voltageV, 1), nominal_v: 400.0 },
          Math.max(0, FEEDER_HARD_CAP_A - target)
        )
      );
    } else if (Number(ctx.voltageV) > 415.0) {
      const target = round(Math.min(ctx.effLimit, Number(ctx.netBase) + 30), 1);
      insights.push(
        insight(
          "R2-voltage-swell",
          "warning",
          `Grid voltage swell at ${round(ctx.voltageV, 1)} V`,
          `Voltage above 415 V raises apparent power on every EVSE. Capping the feeder at ${target} A keeps the transformer inside its insulation envelope.`,
          0.82,
          { kind: "set_fleet_cap", label: `Cap feeder at ${target} A`, params: { cap_a: Math.max(IEC_MIN_A, target) } },
          { voltage_v: round(ctx.voltageV, 1) }
        )
      );
    }

    if (Number(ctx.tempC) > 65 && !ctx.thermalEnabled) {
      insights.push(
        insight(
          "R3-thermal-guard",
          Number(ctx.tempC) > 80 ? "critical" : "warning",
          `Transformer at ${round(ctx.tempC, 1)} °C — derating not automated`,
          "Top-oil temperature crossed the 65 °C derating knee but the thermal drift model is off. Enabling it makes the feeder limit follow the IEC 60076 load curve automatically.",
          0.95,
          { kind: "enable_auto_thermal", label: "Enable Auto Thermal Guard", params: { enabled: true } },
          { transformer_temp_c: round(ctx.tempC, 1), knee_c: 65.0 }
        )
      );
    }

    if (headroom < 12 || risk === "high") {
      const target = round(Math.min(FEEDER_HARD_CAP_A, Math.max(IEC_MIN_A, predicted5m + Math.max(8, 0.25 * headroom))), 1);
      // A cap at the live envelope changes nothing, so the static demo offers advice only.
      const tightens = target < Number(ctx.effLimit) - 0.1;
      const lead = `Live headroom is ${round(headroom, 1)} A and the forecaster projects ${round(predicted5m, 1)} A of base load within 5 minutes (${risk} risk).`;
      const tail = tightens
        ? `Reserving a ${target} A fleet cap keeps total demand under 99 A.`
        : `The feeder already sits at its ${round(ctx.effLimit, 1)} A envelope, so a fleet cap would change nothing; shift flexible load instead.`;
      insights.push(
        insight(
          "R4-congestion",
          headroom < 6 ? "critical" : "warning",
          `Feeder congestion predicted in 5 min (${round(predicted5m, 1)} A base)`,
          `${lead} ${tail}`,
          risk === "high" ? 0.92 : 0.85,
          tightens ? { kind: "set_fleet_cap", label: `Reserve ${target} A fleet cap`, params: { cap_a: target } } : null,
          { headroom_a: round(headroom, 1), predicted_base_5m_a: round(predicted5m, 1), congestion_risk: risk },
          tightens ? Math.max(0, Number(ctx.netBase) + 32 * Number(ctx.activeCount || 0) - target) : 0
        )
      );
    }

    if (Number(ctx.imbalanceA) > 20) {
      insights.push(
        insight(
          "R5-phase-imbalance",
          "warning",
          `3-phase imbalance ${round(ctx.imbalanceA, 1)} A (> 20 A)`,
          "Single-phase vehicles are stacked on the same phase. Round-robin re-assignment across L1/L2/L3 cuts neutral current without touching the total energy budget.",
          0.88,
          { kind: "rebalance_phases", label: "Auto-balance L1 / L2 / L3", params: {} },
          { imbalance_a: round(ctx.imbalanceA, 1) }
        )
      );
    }

    if (ctx.tariffTier === "peak" && Number(ctx.baseLoadA) > 50 && Number(ctx.bessSoc) > 25 && Number(ctx.bessA) < 10 && !ctx.bessEnabled) {
      insights.push(
        insight(
          "R6-bess-peak-shave",
          "warning",
          `Peak tariff ${round(ctx.tariffRate, 2)} TL/kWh — BESS idle at ${round(ctx.bessSoc, 0)}% SoC`,
          "Discharging the stationary battery during the EPDK peak window shaves the most expensive kWh of the day and frees feeder headroom for EVs.",
          0.86,
          { kind: "set_bess_discharge", label: "Discharge BESS at 15 A", params: { amps: 15 } },
          { tariff_tier: ctx.tariffTier, tariff_rate_tl: round(ctx.tariffRate, 2), bess_soc_pct: round(ctx.bessSoc, 0) },
          5
        )
      );
    }

    if (Number(ctx.solarA) > Number(ctx.baseLoadA) && Number(ctx.bessSoc) < 95 && !ctx.bessEnabled) {
      insights.push(
        insight(
          "R7-solar-capture",
          "info",
          `${round(Number(ctx.solarA) - Number(ctx.baseLoadA), 1)} A solar surplus is being exported`,
          "Auto-BESS stores the midday PV surplus instead of exporting it at a low feed-in tariff, so the same kWh can displace peak-hour imports later.",
          0.8,
          { kind: "enable_auto_bess", label: "Enable Auto BESS capture", params: { enabled: true } },
          { solar_a: round(ctx.solarA, 1), base_load_a: round(ctx.baseLoadA, 1) }
        )
      );
    }

    if (ctx.fleetCap != null && !ctx.adminOverride && headroom > 25 && risk === "low" && Number(ctx.tempC) <= 65) {
      insights.push(
        insight(
          "R8-release-cap",
          "info",
          `Agent cap ${round(ctx.fleetCap, 1)} A is no longer required`,
          `Headroom recovered to ${round(headroom, 1)} A with low congestion risk, so the temporary fleet cap can be released to restore full charging speed.`,
          0.9,
          { kind: "clear_fleet_cap", label: "Release agent fleet cap", params: {} },
          { headroom_a: round(headroom, 1), congestion_risk: risk }
        )
      );
    }

    if (ctx.tariffTier === "off_peak" && headroom > 20 && Number(ctx.activeCount) > 0 && ctx.allocationMode !== "soc_priority") {
      insights.push(
        insight(
          "R9-offpeak-priority",
          "info",
          `Off-peak window (${round(ctx.tariffRate, 2)} TL/kWh) with ${round(headroom, 1)} A headroom`,
          "Cheapest energy of the day: switching to SoC-Priority water-filling drains the lowest-SoC vehicles first while the tariff is low.",
          0.75,
          { kind: "set_mode", label: "Switch to SoC-Priority", params: { mode: "soc_priority" } },
          { tariff_tier: ctx.tariffTier, headroom_a: round(headroom, 1) }
        )
      );
    }

    if (Array.isArray(ctx.offline) && ctx.offline.length) {
      const evseId = ctx.offline[0];
      insights.push(
        insight(
          "R10-offline-recovery",
          "warning",
          `${evseId} is OFFLINE (LWT / heartbeat loss)`,
          "A soft OCPP reset re-establishes the WebSocket and clears the stale reservation. The 6 A IEC floor already protects the feeder in the meantime.",
          0.85,
          { kind: "reset_evse", label: `Soft reset ${evseId}`, params: { evse_id: evseId } },
          { offline_evses: ctx.offline }
        )
      );
    }

    const plan = ctx.plan || {};
    if (Number(plan.evsPlanned || 0) > 0 && plan.allFeasible === false) {
      const infeasible = plan.infeasible || [];
      insights.push(
        insight(
          "R11-plan-infeasible",
          "warning",
          `${infeasible.length} vehicle(s) cannot reach target SoC before departure`,
          `The 24 h cost-aware plan leaves ${round(plan.shortfallKwh, 1)} kWh unmet for ${infeasible.join(", ") || "the fleet"} inside the current headroom. SoC-Priority water-filling serves the earliest departures first instead of splitting the deficit evenly across every charger.`,
          0.84,
          { kind: "set_mode", label: "Prioritise earliest departures (SoC-Priority)", params: { mode: "soc_priority" } },
          {
            infeasible_evses: infeasible,
            shortfall_kwh: round(plan.shortfallKwh, 2),
            planned_peak_a: round(plan.peakPlannedTotalA),
            headroom_a: round(headroom, 1),
          }
        )
      );
    } else if (Number(plan.savingsPct || 0) >= 10 && ctx.tariffTier !== "off_peak") {
      const peakHour = plan.peakSlotHour;
      const when = peakHour != null ? `${String(Math.floor(peakHour)).padStart(2, "0")}:${String(Math.round((peakHour % 1) * 60)).padStart(2, "0")}` : "later";
      insights.push(
        insight(
          "R12-plan-savings",
          "info",
          `Shifting EV load saves ${round(plan.savingsTl, 2)} TL (${round(plan.savingsPct)}%)`,
          `Charging immediately (peak ${when}, ${round(plan.peakPlannedTotalA)} A) costs ${round(plan.asapCostTl, 2)} TL against ${round(plan.plannedCostTl, 2)} TL when the ML forecast is followed. This is advisory: the 2 s balancer still owns the PWM duty cycle.`,
          0.8,
          null,
          {
            savings_tl: round(plan.savingsTl, 2),
            savings_pct: round(plan.savingsPct),
            planned_peak_a: round(plan.peakPlannedTotalA),
            peak_slot_hour: peakHour != null ? peakHour : null,
            tariff_tier: ctx.tariffTier,
          }
        )
      );
    }

    if (!insights.length) {
      insights.push(
        insight(
          "R0-healthy",
          "ok",
          "Feeder healthy — no action required",
          `Headroom ${round(headroom, 1)} A, transformer ${round(ctx.tempC, 1)} °C, voltage ${round(ctx.voltageV, 1)} V, congestion risk ${risk}. The 2 s closed loop is already inside every KPI target.`,
          0.99,
          null,
          { headroom_a: round(headroom, 1), congestion_risk: risk }
        )
      );
    }

    insights.sort((a, b) => (SEV_RANK[a.severity] ?? 9) - (SEV_RANK[b.severity] ?? 9) || b.confidence - a.confidence);
    return insights;
  }

  function narrate(ctx, insights) {
    const top = insights && insights[0];
    const local = `Feeder ${round(ctx.netBase, 1)} A base · ${round(ctx.headroom, 1)} A headroom · ${round(ctx.tempC, 1)} °C · ${round(ctx.voltageV, 1)} V · risk ${ctx.congestionRisk || "low"}.`;
    return top ? `${top.title}. ${local}` : local;
  }

  function evsePhasesOf(e) {
    const helpers = window.GridBalanceDemoHelpers;
    if (helpers && typeof helpers.evsePhases === "function") return helpers.evsePhases(e);
    return e.phases === 3 ? ["L1", "L2", "L3"] : [e.assigned_phase || "L1"];
  }

  function bmsCap(soc) {
    if (soc <= 80) return IEC_MAX_A;
    return Math.round(Math.max(IEC_MIN_A, IEC_MAX_A - ((soc - 80) / 20) * (IEC_MAX_A - IEC_MIN_A)) * 10) / 10;
  }

  function naturalLimit(state) {
    const site = Number(state.feederLimitA || 100);
    const temp = Number(state.tempC || 45);
    const voltage = Number(state.voltageV || 400);
    const floor = Math.min(60, site);
    let limit = temp > 65 ? Math.max(floor, site - (temp - 65)) : site;
    if (voltage < 380) limit = Math.max(floor, limit * Math.max(0.75, voltage / 400));
    return round(limit, 1);
  }

  function allocate(evses, netBase, effective, mode, marginA) {
    const margin = marginA != null ? Number(marginA) : 1.0;
    const headroom = Math.max(0, effective - netBase - margin);
    let active = evses.filter(
      (e) =>
        e.connected_vehicle &&
        !["offline", "idle", "full"].includes(e.status) &&
        !(e.v2g_enabled && e.v2g_discharge_a > 0)
    );
    const paused = [];
    const alloc = {};
    evses.forEach((e) => (alloc[e.evse_id] = 0));
    while (active.length) {
      const overloaded = ["L1", "L2", "L3"].find(
        (p) => active.filter((e) => evsePhasesOf(e).includes(p)).length * IEC_MIN_A > headroom + 1e-6
      );
      if (!overloaded) break;
      const victim = active
        .filter((e) => evsePhasesOf(e).includes(overloaded))
        .sort(
          (a, b) =>
            b.soc_pct - a.soc_pct ||
            (a.priority || 1) - (b.priority || 1) ||
            String(b.evse_id).localeCompare(String(a.evse_id))
        )[0];
      active = active.filter((e) => e !== victim);
      paused.push(victim.evse_id);
    }
    active.forEach((e) => (alloc[e.evse_id] = IEC_MIN_A));
    const rem = {};
    ["L1", "L2", "L3"].forEach((p) => {
      rem[p] = Math.max(0, headroom - active.filter((e) => evsePhasesOf(e).includes(p)).length * IEC_MIN_A);
    });
    const caps = {};
    active.forEach((e) => {
      const manual = e.manual_cap_a != null ? Math.max(IEC_MIN_A, Number(e.manual_cap_a)) : IEC_MAX_A;
      caps[e.evse_id] = Math.min(IEC_MAX_A, bmsCap(e.soc_pct), manual);
    });
    for (let iter = 0; iter < 6; iter++) {
      const unsat = active.filter(
        (e) => alloc[e.evse_id] < caps[e.evse_id] - 0.05 && Math.min(...evsePhasesOf(e).map((p) => rem[p])) > 0.05
      );
      if (!unsat.length) break;
      const weights = {};
      unsat.forEach((e) => {
        if (mode === "equal") {
          weights[e.evse_id] = 1.0;
          return;
        }
        const target = e.target_soc_pct != null ? Number(e.target_soc_pct) : 80.0;
        const departure = e.departure_minutes != null ? Number(e.departure_minutes) : 120;
        const neededSoc = Math.max(5.0, target - e.soc_pct);
        const urgency = (neededSoc / Math.max(15, departure)) * 60.0;
        weights[e.evse_id] = Math.max(1.0, (105 - e.soc_pct) * (e.priority || 1) * (1.0 + urgency * 0.25));
      });
      const phaseW = {};
      ["L1", "L2", "L3"].forEach((p) => {
        phaseW[p] = unsat
          .filter((e) => evsePhasesOf(e).includes(p))
          .reduce((s, e) => s + weights[e.evse_id], 0);
      });
      const remSnap = { ...rem };
      unsat.forEach((e) => {
        const ps = evsePhasesOf(e);
        const rate = Math.min(...ps.map((p) => remSnap[p] / Math.max(1e-6, phaseW[p])));
        const grant = Math.min(weights[e.evse_id] * rate, caps[e.evse_id] - alloc[e.evse_id]);
        if (grant > 0) {
          alloc[e.evse_id] += grant;
          ps.forEach((p) => (rem[p] = Math.max(0, rem[p] - grant)));
        }
      });
    }
    Object.keys(alloc).forEach((k) => (alloc[k] = Math.floor(alloc[k] * 10) / 10));
    return { alloc, paused, headroom };
  }

  function evaluate(state, evses, capA, bessA, mode) {
    const natural = naturalLimit(state);
    const effective = capA != null ? round(Math.min(natural, capA), 1) : natural;
    const v2g = evses.reduce(
      (s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0),
      0
    );
    const netBase = round(Math.max(0, Number(state.baseLoadA || 0) - Number(state.solarA || 0) - bessA - v2g), 2);
    const margin = state.safetyMarginA != null ? Number(state.safetyMarginA) : 1.0;
    const { alloc, paused } = allocate(evses, netBase, effective, mode, margin);
    const evLoad = round(Object.values(alloc).reduce((s, v) => s + v, 0), 2);
    const total = round(netBase + evLoad, 2);
    const phaseLoads = {};
    ["L1", "L2", "L3"].forEach((p) => {
      phaseLoads[p] = round(netBase + evses.filter((e) => evsePhasesOf(e).includes(p)).reduce((s, e) => s + (alloc[e.evse_id] || 0), 0), 1);
    });
    const imbalance = round(Math.max(...Object.values(phaseLoads)) - Math.min(...Object.values(phaseLoads)), 1);
    const eligible = evses.filter(
      (e) =>
        e.connected_vehicle &&
        !["offline", "idle", "full"].includes(e.status) &&
        !(e.v2g_enabled && e.v2g_discharge_a > 0)
    );
    const unmanagedEv = eligible.length * IEC_MAX_A;
    const unmanagedTotal = round(netBase + unmanagedEv, 2);
    const rate = Number(state.tariffRate || 3.2);
    const kwh = round((1.7320508 * Number(state.voltageV || 400) * total) / 1000, 2);
    const breach = total > effective - margin + 0.05;
    return {
      verdict: total > effective ? "violation" : breach ? "tight" : "safe",
      effective_limit_a: effective,
      natural_limit_a: natural,
      net_base_a: netBase,
      managed_ev_load_a: evLoad,
      total_a: total,
      headroom_a: round(Math.max(0, effective - margin - total), 2),
      margin_headroom_a: round(effective - margin - total, 2),
      exceedance: breach,
      bess_discharge_a: round(bessA, 1),
      bess_soc_after_1h_pct: round(Math.max(15, Number(state.bessSoc || 80) - bessA), 1),
      allocation_mode: mode,
      phase_loads_a: phaseLoads,
      phase_imbalance_a: imbalance,
      paused_evses: paused,
      unmanaged_ev_load_a: round(unmanagedEv, 2),
      unmanaged_total_a: unmanagedTotal,
      peak_shaved_a: round(Math.max(0, unmanagedTotal - Math.max(total, effective)), 2),
      energy_kwh_per_hour: kwh,
      cost_tl_per_hour: round(kwh * rate, 2),
      tariff_tier: state.tariffTier || "standard",
      tariff_rate_per_kwh: rate,
      allocations: alloc,
    };
  }

  function simulatePlan(state, options) {
    const opts = options || {};
    const evses = (state.evses || []).map((e) => ({ ...e }));
    const mode = opts.allocation_mode || state.mode || "equal";
    const capRaw = opts.cap_a !== undefined ? opts.cap_a : state.agentCapA;
    const siteLimit = Number(state.feederLimitA || 100);
    const natural = naturalLimit(state);
    const cap = capRaw == null ? null : round(Math.max(IEC_MIN_A, Math.min(Number(capRaw), natural)), 1);
    const bess = round(Math.max(0, Math.min(Number(opts.bess_discharge_a != null ? opts.bess_discharge_a : state.bessA || 0), 20)), 1);

    const before = evaluate(state, evses, state.agentCapA, Number(state.bessA || 0), state.mode || "equal");
    let target = evses;
    if (opts.rebalance_phases) {
      const phases = ["L1", "L2", "L3"];
      let idx = 0;
      target = evses.map((e) => {
        if (e.phases === 1) {
          const copy = { ...e, assigned_phase: phases[idx % 3] };
          idx += 1;
          return copy;
        }
        return { ...e };
      });
    }
    const after = evaluate(state, target, cap, bess, mode);
    const perEvse = target.map((e) => ({
      evse_id: e.evse_id,
      phase: String(e.assigned_phase),
      phases: e.phases,
      before_a: before.allocations[e.evse_id] || 0,
      after_a: after.allocations[e.evse_id] || 0,
      delta_a: round((after.allocations[e.evse_id] || 0) - (before.allocations[e.evse_id] || 0), 1),
    }));
    const notes = [];
    if (after.verdict === "violation") notes.push(`Plan exceeds the ${Number(after.effective_limit_a).toFixed(1)} A envelope.`);
    else if (after.verdict === "tight") notes.push("Plan eats the safety margin; expect throttling on the next surge.");
    if (cap != null && cap < before.effective_limit_a - 0.1) {
      notes.push(`Temporary cap narrows the envelope from ${Number(before.effective_limit_a).toFixed(1)} A to ${Number(after.effective_limit_a).toFixed(1)} A.`);
    }
    if (after.phase_imbalance_a < before.phase_imbalance_a - 1) {
      notes.push(`Rebalancing cuts neutral current by ${Number(before.phase_imbalance_a - after.phase_imbalance_a).toFixed(1)} A.`);
    }
    if (bess > (Number(state.bessA) || 0) + 0.1) {
      notes.push(`BESS discharge frees ${(bess - (Number(state.bessA) || 0)).toFixed(1)} A of headroom.`);
    }
    return {
      verdict: after.verdict,
      feasible: after.verdict !== "violation",
      scenario: { cap_a: cap, bess_discharge_a: bess, allocation_mode: mode, rebalance_phases: Boolean(opts.rebalance_phases) },
      before,
      after,
      delta: {
        total_a: round(after.total_a - before.total_a, 2),
        headroom_a: round(after.headroom_a - before.headroom_a, 2),
        phase_imbalance_a: round(after.phase_imbalance_a - before.phase_imbalance_a, 2),
        cost_tl_per_hour: round(after.cost_tl_per_hour - before.cost_tl_per_hour, 2),
        energy_kwh_per_hour: round(after.energy_kwh_per_hour - before.energy_kwh_per_hour, 2),
      },
      per_evse: perEvse,
      notes,
    };
  }

  window.GridBalanceAgentRules = {
    computeAgentInsights,
    narrate,
    simulatePlan,
    naturalLimit,
    IEC_MIN_A,
    IEC_MAX_A,
    FEEDER_HARD_CAP_A,
  };
})();
