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
          (severity === "critical" || severity === "warning")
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
      insights.push(
        insight(
          "R4-congestion",
          headroom < 6 ? "critical" : "warning",
          `Feeder congestion predicted in 5 min (${round(predicted5m, 1)} A base)`,
          `Live headroom is ${round(headroom, 1)} A and the forecaster projects ${round(predicted5m, 1)} A of base load within 5 minutes (${risk} risk). Reserving a ${target} A fleet cap keeps total demand under 99 A.`,
          risk === "high" ? 0.92 : 0.85,
          { kind: "set_fleet_cap", label: `Reserve ${target} A fleet cap`, params: { cap_a: target } },
          { headroom_a: round(headroom, 1), predicted_base_5m_a: round(predicted5m, 1), congestion_risk: risk },
          Math.max(0, Number(ctx.netBase) + 32 * Number(ctx.activeCount || 0) - target)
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

    if (ctx.fleetCap != null && headroom > 25 && risk === "low" && Number(ctx.tempC) <= 65) {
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
          0.65,
          { kind: "reset_evse", label: `Soft reset ${evseId}`, params: { evse_id: evseId } },
          { offline_evses: ctx.offline }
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

  window.GridBalanceAgentRules = { computeAgentInsights, narrate, IEC_MIN_A, IEC_MAX_A, FEEDER_HARD_CAP_A };
})();
