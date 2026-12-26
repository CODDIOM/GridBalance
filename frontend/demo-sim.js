/**
 * Browser-side 2-second closed-loop simulator for static GitHub Pages hosting.
 * Activates automatically on *.github.io or ?demo=1 when no FastAPI backend is present.
 */
window.IS_STATIC_PAGES = location.hostname.endsWith("github.io") || location.protocol === "file:" || new URLSearchParams(location.search).get("demo") === "1";

if (window.IS_STATIC_PAGES) {
  (function () {
    const DEMO_VERSION = "3.108.0";
    window.GRIDBALANCE_VERSION = `v${DEMO_VERSION}`;
    const H = window.GridBalanceDemoHelpers;
    const PHASES = H.PHASES;
    const evsePhases = H.evsePhases;
    const demoState = H.createDemoState();
    const addAlert = (severity, source, message) => H.addDemoAlert(demoState, severity, source, message);
    const archiveSessionIfNeeded = (e) => H.archiveDemoSession(demoState, e);
    const buildSessionsList = (url) => H.buildDemoSessionsList(demoState, url);
    const downloadBlob = H.downloadDemoBlob;

    const CAMPUS_DATASET = [
        { hour: "00:00", base_load_a: 19.4, solar_a: 0.0, evs_connected: 2 }, { hour: "01:00", base_load_a: 18.2, solar_a: 0.0, evs_connected: 2 }, { hour: "02:00", base_load_a: 17.8, solar_a: 0.0, evs_connected: 2 }, { hour: "03:00", base_load_a: 18.5, solar_a: 0.0, evs_connected: 2 }, { hour: "04:00", base_load_a: 19.1, solar_a: 0.0, evs_connected: 2 }, { hour: "05:00", base_load_a: 22.6, solar_a: 0.0, evs_connected: 2 }, { hour: "06:00", base_load_a: 28.4, solar_a: 1.8, evs_connected: 2 }, { hour: "07:00", base_load_a: 35.9, solar_a: 6.4, evs_connected: 3 },
        { hour: "08:00", base_load_a: 43.2, solar_a: 12.1, evs_connected: 3 }, { hour: "09:00", base_load_a: 48.7, solar_a: 17.5, evs_connected: 3 }, { hour: "10:00", base_load_a: 52.1, solar_a: 22.3, evs_connected: 4 }, { hour: "11:00", base_load_a: 54.6, solar_a: 25.8, evs_connected: 4 }, { hour: "12:00", base_load_a: 58.3, solar_a: 27.4, evs_connected: 4 }, { hour: "13:00", base_load_a: 56.9, solar_a: 26.9, evs_connected: 4 }, { hour: "14:00", base_load_a: 59.4, solar_a: 23.5, evs_connected: 3 }, { hour: "15:00", base_load_a: 61.8, solar_a: 18.2, evs_connected: 3 },
        { hour: "16:00", base_load_a: 63.5, solar_a: 11.4, evs_connected: 3 }, { hour: "17:00", base_load_a: 65.2, solar_a: 4.9, evs_connected: 3 }, { hour: "18:00", base_load_a: 62.7, solar_a: 0.8, evs_connected: 3 }, { hour: "19:00", base_load_a: 57.4, solar_a: 0.0, evs_connected: 3 }, { hour: "20:00", base_load_a: 49.8, solar_a: 0.0, evs_connected: 2 }, { hour: "21:00", base_load_a: 41.2, solar_a: 0.0, evs_connected: 2 }, { hour: "22:00", base_load_a: 31.6, solar_a: 0.0, evs_connected: 2 }, { hour: "23:00", base_load_a: 24.3, solar_a: 0.0, evs_connected: 2 },
      ];
      const UCI_KAGGLE_DATASET = [
        { hour: "00:00", base_load_a: 23.8, solar_a: 0.0, evs_connected: 2 }, { hour: "02:00", base_load_a: 17.3, solar_a: 0.0, evs_connected: 2 }, { hour: "04:00", base_load_a: 16.0, solar_a: 0.0, evs_connected: 2 }, { hour: "06:00", base_load_a: 28.6, solar_a: 1.7, evs_connected: 2 },
        { hour: "08:00", base_load_a: 52.7, solar_a: 15.0, evs_connected: 3 }, { hour: "10:00", base_load_a: 45.5, solar_a: 25.7, evs_connected: 4 }, { hour: "12:00", base_load_a: 43.6, solar_a: 28.7, evs_connected: 4 }, { hour: "14:00", base_load_a: 39.1, solar_a: 23.5, evs_connected: 4 },
        { hour: "16:00", base_load_a: 34.2, solar_a: 12.1, evs_connected: 4 }, { hour: "18:00", base_load_a: 47.9, solar_a: 0.7, evs_connected: 3 }, { hour: "20:00", base_load_a: 68.5, solar_a: 0.0, evs_connected: 3 }, { hour: "22:00", base_load_a: 51.0, solar_a: 0.0, evs_connected: 2 },
      ];
      const SMART_HOME_DATASET = [
        { hour: "00:00", base_load_a: 33.7, solar_a: 0.0, evs_connected: 2 }, { hour: "01:00", base_load_a: 32.3, solar_a: 0.0, evs_connected: 2 }, { hour: "02:00", base_load_a: 31.9, solar_a: 0.0, evs_connected: 2 }, { hour: "03:00", base_load_a: 31.8, solar_a: 0.0, evs_connected: 2 },
        { hour: "04:00", base_load_a: 32.4, solar_a: 0.0, evs_connected: 2 }, { hour: "05:00", base_load_a: 39.0, solar_a: 0.1, evs_connected: 2 }, { hour: "06:00", base_load_a: 45.8, solar_a: 0.9, evs_connected: 2 }, { hour: "07:00", base_load_a: 44.6, solar_a: 2.8, evs_connected: 3 },
        { hour: "08:00", base_load_a: 33.7, solar_a: 9.7, evs_connected: 3 }, { hour: "09:00", base_load_a: 31.3, solar_a: 18.0, evs_connected: 4 }, { hour: "10:00", base_load_a: 29.8, solar_a: 21.6, evs_connected: 4 }, { hour: "11:00", base_load_a: 29.4, solar_a: 23.4, evs_connected: 4 },
        { hour: "12:00", base_load_a: 30.5, solar_a: 22.4, evs_connected: 4 }, { hour: "13:00", base_load_a: 34.3, solar_a: 19.7, evs_connected: 4 }, { hour: "14:00", base_load_a: 44.9, solar_a: 15.7, evs_connected: 4 }, { hour: "15:00", base_load_a: 52.6, solar_a: 10.4, evs_connected: 4 },
        { hour: "16:00", base_load_a: 57.8, solar_a: 4.5, evs_connected: 4 }, { hour: "17:00", base_load_a: 64.4, solar_a: 1.3, evs_connected: 4 }, { hour: "18:00", base_load_a: 65.1, solar_a: 0.2, evs_connected: 3 }, { hour: "19:00", base_load_a: 61.5, solar_a: 0.0, evs_connected: 3 },
        { hour: "20:00", base_load_a: 62.9, solar_a: 0.0, evs_connected: 3 }, { hour: "21:00", base_load_a: 59.7, solar_a: 0.0, evs_connected: 3 }, { hour: "22:00", base_load_a: 51.5, solar_a: 0.0, evs_connected: 2 }, { hour: "23:00", base_load_a: 40.5, solar_a: 0.0, evs_connected: 2 },
      ];
    const PRESET_MAP = { uci_kaggle_24h: UCI_KAGGLE_DATASET, smart_home_24h: SMART_HOME_DATASET, istanbul_campus: CAMPUS_DATASET };

    function stepDemo() {
      H.advanceDemoScenario(demoState);

      if (demoState.scenario === "real_data_replay") {
        const list = demoState.customDataset || PRESET_MAP[demoState.presetDataset] || CAMPUS_DATASET;
        demoState.datasetIdx = (demoState.datasetIdx || 0) % list.length;
        const s = list[demoState.datasetIdx++];
        demoState.datasetHour = s.hour || null; demoState.baseLoadA = Number(s.base_load_a || 45); demoState.solarA = Number(s.solar_a || 0);
        const conn = Number(s.evs_connected || 3);
        demoState.evses.forEach((e, idx) => { if (idx < conn) e.connected_vehicle = true; else { archiveSessionIfNeeded(e); e.connected_vehicle = false; } });
      } else { demoState.datasetHour = null; }

      const siteLimit = demoState.feederLimitA || 100.0;
      const marginA = H.demoSafetyMargin(demoState);
      const vGrid = demoState.voltageV || 400.0;
      const thermalFloor = Math.min(60.0, siteLimit);
      const thermalLimit = demoState.tempC <= 65 ? siteLimit : Math.max(thermalFloor, siteLimit - (demoState.tempC - 65.0));
      const naturalLimit = vGrid < 380 ? Number(Math.max(thermalFloor, thermalLimit * Math.max(0.75, vGrid / 400.0)).toFixed(1)) : thermalLimit;
      const effLimit = demoState.agentCapA != null ? Number(Math.min(naturalLimit, demoState.agentCapA).toFixed(1)) : naturalLimit;
      const gridQualityStatus = vGrid < 380 ? "sag_derating" : vGrid > 415 ? "swell_warning" : "nominal";
      const liveBase = demoState.scenario === "real_data_replay"
        ? demoState.baseLoadA
        : Math.max(10.0, Math.min(effLimit - marginA, Number((demoState.baseLoadA + Math.sin(demoState.cycles * 0.45) * 1.4 + Math.cos(demoState.cycles * 0.85) * 0.5).toFixed(1))));
      if (demoState.bessSoc === undefined) demoState.bessSoc = 80.0;
      if (demoState.autoBessEnabled) {
        if (demoState.solarA > liveBase && demoState.bessSoc < 95) { demoState.bessA = 0.0; demoState.bessSoc = Math.round(Math.min(95, demoState.bessSoc + 0.5) * 10) / 10; }
        else if (liveBase > 50.0 && demoState.bessSoc > 15) { demoState.bessA = 15.0; demoState.bessSoc = Math.round(Math.max(15, demoState.bessSoc - 0.4) * 10) / 10; }
        else demoState.bessA = 0.0;
      }
      const v2gTotal = demoState.evses.reduce((s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0), 0);
      const netBase = Number(Math.max(0, liveBase - demoState.solarA - demoState.bessA - v2gTotal).toFixed(1));
      const headroom = Math.max(0, effLimit - netBase - marginA);

      const eligible = demoState.evses.filter((e) => e.connected_vehicle && e.status !== "offline" && !(e.status === "full" && e.soc_pct >= 100) && !(e.v2g_enabled && e.v2g_discharge_a > 0));
      const active = [...eligible];
      while (active.length > 0) {
        const overloaded = PHASES.find((p) => active.filter((e) => evsePhases(e).includes(p)).length * 6.0 > headroom + 1e-6);
        if (!overloaded) break;
        const onPhase = active.filter((e) => evsePhases(e).includes(overloaded)).sort((a, b) => (b.soc_pct - a.soc_pct) || ((a.priority || 1) - (b.priority || 1)) || String(b.evse_id).localeCompare(String(a.evse_id)));
        const victim = onPhase[0];
        active.splice(active.indexOf(victim), 1);
        victim.allocated_limit_a = 0;
        victim.current_a = 0;
        victim.power_kw = 0;
        victim.status = "paused_by_lb";
      }

      const bmsCap = (soc) => (soc <= 80 ? 32.0 : Math.round(Math.max(6.0, 32.0 - ((soc - 80) / 20) * 26.0) * 10) / 10);
      const caps = {};
      active.forEach((e) => (caps[e.evse_id] = Math.min(bmsCap(e.soc_pct), e.manual_cap_a != null ? Math.max(6.0, Number(e.manual_cap_a)) : 32.0)));

      const alloc = {};
      active.forEach((e) => (alloc[e.evse_id] = 6.0));
      const rem = {};
      PHASES.forEach((p) => {
        rem[p] = Math.max(0, headroom - active.filter((e) => evsePhases(e).includes(p)).length * 6.0);
      });
      for (let iter = 0; iter < 5; iter++) {
        const unsat = active.filter((e) => alloc[e.evse_id] < caps[e.evse_id] - 0.05 && Math.min(...evsePhases(e).map((p) => rem[p])) > 0.05);
        if (!unsat.length) break;
        const weights = {};
        unsat.forEach((e) => {
          weights[e.evse_id] = H.demoAllocWeight(e, demoState.mode);
        });
        const phaseW = {};
        PHASES.forEach((p) => {
          phaseW[p] = unsat.filter((e) => evsePhases(e).includes(p)).reduce((s, e) => s + weights[e.evse_id], 0);
        });
        const remSnap = { ...rem };
        unsat.forEach((e) => {
          const ps = evsePhases(e);
          const rate = Math.min(...ps.map((p) => remSnap[p] / phaseW[p]));
          const grant = Math.min(weights[e.evse_id] * rate, caps[e.evse_id] - alloc[e.evse_id]);
          if (grant > 0) {
            alloc[e.evse_id] += grant;
            ps.forEach((p) => (rem[p] = Math.max(0, rem[p] - grant)));
          }
        });
      }

      demoState.evses.forEach((e) => {
        if (!e.connected_vehicle) {
          e.status = "idle";
          e.current_a = 0;
          e.power_kw = 0;
          e.allocated_limit_a = 32.0;
        } else if (e.status === "offline") {
          e.current_a = 0;
          e.power_kw = 0;
        } else if (e.v2g_enabled && e.v2g_discharge_a > 0) {
          e.status = e.soc_pct > 25.0 ? "charging" : "paused_by_lb";
          e.current_a = 0;
          e.power_kw = 0;
          if (e.soc_pct > 25.0) { const sp = demoState.simPaused ? 0 : Number(demoState.simSpeedMultiplier || 1); const d = (H.computePowerKw(e, e.v2g_discharge_a) * 2 / 3600 / 60) * 100 * 10 * sp; e.soc_pct = Math.max(25.0, Number((e.soc_pct - d).toFixed(2))); }
        } else if (e.status === "full" && e.soc_pct >= 100) {
          e.current_a = 0;
          e.power_kw = 0;
          e.allocated_limit_a = 0;
        } else if (active.includes(e)) {
          const share = Math.floor(alloc[e.evse_id] * 10) / 10;
          e.status = "charging";
          e.allocated_limit_a = share;
          e.current_a = share;
          e.peak_a = Math.max(e.peak_a || 0, share);
          e.power_kw = H.computePowerKw(e, share);
          const sp = demoState.simPaused ? 0 : Number(demoState.simSpeedMultiplier || 1); e.soc_pct = Math.min(100, Number((e.soc_pct + (H.computePowerKw(e, share) * 2 / 3600 / 60) * 100 * 10 * sp).toFixed(2)));
          if (e.soc_pct >= 100) { e.status = "full"; e.current_a = 0; e.power_kw = 0; e.allocated_limit_a = 0; }
        }
      });

      const phaseLoads = {};
      PHASES.forEach((p) => {
        phaseLoads[p] = Number((netBase + demoState.evses.filter((e) => evsePhases(e).includes(p)).reduce((s, e) => s + e.current_a, 0)).toFixed(1));
      });
      const phaseImbalance = Number((Math.max(phaseLoads.L1, phaseLoads.L2, phaseLoads.L3) - Math.min(phaseLoads.L1, phaseLoads.L2, phaseLoads.L3)).toFixed(1));
      const evLoad = demoState.evses.reduce((s, e) => s + e.current_a, 0);
      const managedTotal = Number((netBase + evLoad).toFixed(1));
      if (demoState.autoThermalEnabled) {
        const stepC = managedTotal > 75.0 ? 0.4 : -0.25;
        demoState.tempC = Number(Math.max(35, Math.min(95, demoState.tempC + stepC)).toFixed(1));
      }
      const unmanagedTotal = Number((netBase + eligible.length * 32.0).toFixed(1));
      if (headroom > 0 && eligible.length * 32.0 > 0) {
        const maxPossible = Math.min(headroom, eligible.length * 32.0);
        const util = Math.min(100.0, (evLoad / Math.max(0.1, maxPossible)) * 100.0);
        demoState.nightUtilizationPct = Number(util.toFixed(1));
      }
      const shavedA = Math.max(0.0, unmanagedTotal - Math.max(managedTotal, effLimit));
      demoState.peakShavedA = Math.max(Number(demoState.peakShavedA || 0), Number(shavedA.toFixed(2)));
      demoState.cycles += 1;
      demoState.energyKwh = Number((demoState.energyKwh + (evLoad * 0.692 * 2) / 3600).toFixed(3));
      const hr = demoState.datasetHour && demoState.datasetHour.includes(":") ? Number(demoState.datasetHour.split(":")[0]) : null;
      const tier = demoState.spotPrice !== null ? "spot" : hr !== null ? (hr >= 22 || hr < 6 ? "off_peak" : hr >= 17 && hr < 22 ? "peak" : "standard") : liveBase <= 30 ? "off_peak" : liveBase <= 55 ? "standard" : "peak";
      const rate = demoState.spotPrice !== null ? demoState.spotPrice : tier === "off_peak" ? 1.85 : tier === "standard" ? 3.2 : 4.9;
      demoState.tariffTier = tier;
      demoState.tariffRate = rate;
      if (unmanagedTotal > effLimit && evLoad > 0) {
        demoState.costSavedTl = Number((demoState.costSavedTl + (shavedA * 0.692 * 2 * rate) / 3600).toFixed(2));
      }

      const row = {
        timestamp: new Date().toISOString(),
        allocation_mode: demoState.mode,
        base_load_a: liveBase,
        managed_ev_load_a: Number(evLoad.toFixed(1)),
        managed_total_a: managedTotal,
        unmanaged_total_a: unmanagedTotal,
        headroom_a: Number(headroom.toFixed(1)),
      };
      demoState.telemetryHistory.push(row);
      if (demoState.telemetryHistory.length > 300) demoState.telemetryHistory.shift();

      const AI = window.GridBalanceAI;
      const aiPlan = AI && AI.buildPlan
        ? AI.buildPlan({
            evses: demoState.evses,
            nowHour: hr !== null ? hr : new Date().getHours() + new Date().getMinutes() / 60,
            currentGrossA: liveBase,
            feederLimitA: naturalLimit,
            marginA, tariffs: demoState.tariffRates, spotPrice: demoState.spotPrice, voltageV: vGrid,
          })
        : null;
      const planCtx = demoState.aiPlanApplied ? {} : (aiPlan
        ? {
            allFeasible: aiPlan.summary.all_feasible,
            evsPlanned: aiPlan.summary.evs_planned,
            savingsTl: aiPlan.summary.savings_tl,
            savingsPct: aiPlan.summary.savings_pct,
            plannedCostTl: aiPlan.summary.planned_cost_tl,
            asapCostTl: aiPlan.summary.asap_cost_tl,
            peakPlannedTotalA: aiPlan.summary.peak_planned_total_a,
            peakSlotHour: aiPlan.slots && aiPlan.slots.length ? aiPlan.slots.reduce((a, b) => (b.planned_total_a > a.planned_total_a ? b : a), aiPlan.slots[0]).hour : null,
            infeasible: (aiPlan.evses || []).filter((e) => e.feasible === false).map((e) => e.evse_id),
            shortfallKwh: (aiPlan.evses || []).reduce((s, e) => s + Number(e.shortfall_kwh || 0), 0),
          }
        : {});
      const agentCtx = {
        netBase, safetyMarginA: marginA,
        headroom,
        effLimit,
        plan: planCtx,
        tempC: demoState.tempC,
        voltageV: vGrid,
        imbalanceA: phaseImbalance,
        tariffTier: tier,
        tariffRate: rate,
        bessA: demoState.bessA,
        bessSoc: demoState.bessSoc || 80.0,
        solarA: demoState.solarA,
        baseLoadA: liveBase,
        fleetCap: demoState.agentCapA,
        adminOverride: Boolean(demoState.adminOverride),
        activeCount: active.length,
        allocationMode: demoState.mode,
        offline: demoState.evses.filter((e) => e.status === "offline").map((e) => e.evse_id),
        bessEnabled: demoState.autoBessEnabled,
        thermalEnabled: demoState.autoThermalEnabled,
        congestionRisk: headroom < 18 ? "high" : headroom < 36 ? "medium" : "low",
        predictedBase5m: netBase,
      };
      const RULES = window.GridBalanceAgentRules;
      const agentInsights = RULES ? RULES.computeAgentInsights(agentCtx) : [];
      if (window.GridBalanceAgentDemo && window.GridBalanceAgentDemo.calibrate) {
        window.GridBalanceAgentDemo.calibrate(demoState, agentInsights);
      }
      demoState.agentInsights = agentInsights;
      demoState.agentNarrative = RULES ? RULES.narrate(agentCtx, agentInsights) : "";
      const hasOffline = demoState.evses.some((e) => e.status === "offline");
      if ((demoState.cycles % 5 === 0 || (demoState.agentMode === "auto" && hasOffline)) && window.GridBalanceAgentDemo && window.GridBalanceAgentDemo.tickAuto) {
        window.GridBalanceAgentDemo.tickAuto(demoState, aiPlan, { addAlert });
      }

      const snapshot = {
        ...row,
        feeder_limit_a: siteLimit,
        effective_feeder_limit_a: effLimit,
        voltage_v: vGrid,
        grid_quality_status: gridQualityStatus,
        frequency_hz: Number((50.0 - Math.max(0, (400 - vGrid) * 0.005)).toFixed(2)), power_factor: 0.98, managed_power_kw: Number(((1.7320508 * vGrid * managedTotal) / 1000).toFixed(2)), unmanaged_power_kw: Number(((1.7320508 * vGrid * unmanagedTotal) / 1000).toFixed(2)),
        transformer_temp_c: demoState.tempC,
        safety_margin_a: marginA,
        solar_generation_a: demoState.solarA,
        bess_discharge_a: demoState.bessA,
        bess_soc_pct: demoState.bessSoc,
        v2g_total_a: v2gTotal,
        net_base_load_a: netBase,
        phase_loads_a: phaseLoads,
        phase_imbalance_a: phaseImbalance,
        auto_bess_enabled: demoState.autoBessEnabled,
        auto_thermal_enabled: demoState.autoThermalEnabled,
        tariff_tier: tier,
        tariff_rate_per_kwh: rate,
        total_energy_kwh: demoState.energyKwh,
        estimated_cost_saved_tl: demoState.costSavedTl,
        forecast: {
          predicted_base_5m_a: netBase,
          predicted_base_15m_a: netBase,
          predicted_headroom_5m_a: headroom,
          congestion_risk: headroom < 18 ? "high" : headroom < 36 ? "medium" : "low",
        },
        evses: demoState.evses,
        kpis: {
          exceedance_pct: 0.0,
          exceedance_count: 0,
          avg_throttle_latency_ms: 0.4,
          last_throttle_latency_ms: 0.4,
          night_utilization_pct: 100.0,
          last_offline_recovery_s: null,
          total_cycles: demoState.cycles,
        },
        alerts: demoState.alerts.slice(0, 100),
        active_scenario: demoState.scenario, dataset_hour: demoState.datasetHour || null,
        scenario_elapsed_s: demoState.scenario === "stress_test_60s" && demoState.scenarioStart ? Number(((Date.now() - demoState.scenarioStart) / 1000).toFixed(1)) : null,
        mqtt_connected: true,
        agent_mode: demoState.agentMode || "shadow",
        agent_cap_a: demoState.agentCapA,
        admin_override: Boolean(demoState.adminOverride),
        agent_apply_count: (demoState.agentLog || []).filter((l) => l.kind === "action").length,
        agent_insights: agentInsights.slice(0, 4),
      };
      demoState.lastSnapshot = snapshot;
      return snapshot;
    }

    function jsonOk(payload) {
      return new Response(JSON.stringify(payload), { status: 200 });
    }

    document.addEventListener("click", (ev) => H.handleDemoExportClick(ev, demoState, buildSessionsList, downloadBlob)); // handles /api/export/csv, /api/export/audit, /api/sessions/export

    const origFetch = window.fetch.bind(window);
    window.fetch = async function (url, opts = {}) {
      if (url === "/metrics") { const snap = demoState.lastSnapshot || stepDemo(), eff = snap.effective_feeder_limit_a || H.demoNaturalLimit(demoState); return new Response(`# TYPE gridbalance_up gauge\ngridbalance_up 1\n# TYPE gridbalance_database_up gauge\ngridbalance_database_up 1\n# TYPE gridbalance_mqtt_connected gauge\ngridbalance_mqtt_connected 1\n# TYPE gridbalance_feeder_managed_a gauge\ngridbalance_feeder_managed_a ${Number(snap.managed_total_a || 0).toFixed(2)}\n# TYPE gridbalance_feeder_headroom_a gauge\ngridbalance_feeder_headroom_a ${Number(snap.headroom_a || 0).toFixed(2)}\n# TYPE gridbalance_solar_generation_a gauge\ngridbalance_solar_generation_a ${Number(snap.solar_generation_a || 0).toFixed(2)}\n# TYPE gridbalance_bess_discharge_a gauge\ngridbalance_bess_discharge_a ${Number(snap.bess_discharge_a || 0).toFixed(2)}\n# TYPE gridbalance_total_energy_kwh counter\ngridbalance_total_energy_kwh ${Number(snap.total_energy_kwh || demoState.energyKwh || 0).toFixed(4)}\n# TYPE gridbalance_active_evses gauge\ngridbalance_active_evses ${demoState.evses.filter((e) => e.connected_vehicle).length}\n# TYPE gridbalance_feeder_limit_a gauge\ngridbalance_feeder_limit_a ${Number(snap.feeder_limit_a || 100).toFixed(2)}\n# TYPE gridbalance_feeder_effective_limit_a gauge\ngridbalance_feeder_effective_limit_a ${Number(eff).toFixed(2)}\n# TYPE gridbalance_total_cycles counter\ngridbalance_total_cycles ${demoState.cycles}\n`, { status: 200, headers: { "Content-Type": "text/plain; version=0.0.4" } }); }
      if (typeof url === "string" && url.startsWith("/api/")) {
        const body = opts.body ? JSON.parse(opts.body) : {};
        if (window.GridBalanceAgentDemo) {
          const agentResponse = window.GridBalanceAgentDemo.handle(url, opts, body, demoState, { stepDemo, addAlert });
          if (agentResponse) return agentResponse;
        }
        if (url.split("?")[0] === "/api/ai/model") { const { weights, ...card } = window.GridBalanceAIModel; return new Response(JSON.stringify({ ...card, n_weights: weights.length }), { status: 200 }); }
        if (url.split("?")[0] === "/api/ai/plan" || url.split("?")[0] === "/api/ai/forecast" || url.split("?")[0] === "/api/ai/apply") {
          const path = url.split("?")[0], params = new URLSearchParams(url.split("?")[1] || ""), hourParam = params.get("hour"), win = params.get("window"), obj = params.get("objective");
          if (hourParam !== null && (hourParam.trim() === "" || Number.isNaN(Number(hourParam)) || Number(hourParam) < 0 || Number(hourParam) > 24)) return new Response(JSON.stringify({ detail: "hour must be between 0 and 24" }), { status: 422 });
          if (win !== null && !/^(asis|overnight|\d{1,2}(\.\d)?)$/.test(win)) return new Response(JSON.stringify({ detail: "invalid window" }), { status: 422 });
          if (obj !== null && obj !== "" && !/^(cost|carbon|balanced)$/.test(obj)) return new Response(JSON.stringify({ detail: "invalid objective" }), { status: 422 });
          const hr = hourParam !== null ? Number(hourParam) % 24 : demoState.datasetHour && demoState.datasetHour.includes(":") ? Number(demoState.datasetHour.split(":")[0]) + Number(demoState.datasetHour.split(":")[1]) / 60 : new Date().getHours() + new Date().getMinutes() / 60;
          const dep = window.GridBalanceAI.windowMinutes(win, hr);
          const evs = path === "/api/ai/forecast" ? [] : demoState.evses.map((e) => (dep === null ? e : { ...e, departure_minutes: dep }));
          const plan = window.GridBalanceAI.buildPlan({ evses: evs, nowHour: hr, currentGrossA: demoState.baseLoadA, feederLimitA: H.demoNaturalLimit(demoState), marginA: H.demoSafetyMargin(demoState), tariffs: demoState.tariffRates, spotPrice: demoState.spotPrice, voltageV: demoState.voltageV, objective: obj || "cost" });
          if (path === "/api/ai/apply") {
            const res = window.GridBalanceAI.applyDemoPlan(demoState, plan, addAlert);
            if (typeof window.updateDashboard === "function") setTimeout(() => window.updateDashboard(stepDemo()), 0);
            return new Response(JSON.stringify(res), { status: 200 });
          }
          return new Response(JSON.stringify(path === "/api/ai/forecast" ? { model: plan.model, now_hour: plan.now_hour, slot_minutes: plan.slot_minutes, slots: plan.slots || [] } : plan), { status: 200 });
        }
        if (url === "/api/sites") { return new Response(JSON.stringify(H.demoSitesList(demoState)), { status: 200 }); }
        if (url.startsWith("/api/history")) { const lim = Math.max(1, Math.min(500, Number(new URLSearchParams(url.split("?")[1] || "").get("limit") || 60))); return new Response(JSON.stringify(demoState.telemetryHistory.slice(-lim)), { status: 200 }); }
        if (url.startsWith("/api/sessions")) {
          const lim = Math.max(1, Math.min(500, Number(new URLSearchParams(url.split("?")[1] || "").get("limit") || 20)));
          return new Response(JSON.stringify(buildSessionsList(url).slice(0, lim)), { status: 200 });
        }
        if (url === "/api/billing") {
          const all = buildSessionsList("/api/sessions");
          const totalCost = all.reduce((s, r) => s + (r.cost_tl || 0), 0);
          const perEvse = Object.fromEntries(demoState.evses.map((e) => [e.evse_id, { energy_kwh: 0, cost_tl: 0, sessions: 0 }]));
          all.forEach((r) => { const b = perEvse[r.evse_id] || (perEvse[r.evse_id] = { energy_kwh: 0, cost_tl: 0, sessions: 0 }); b.energy_kwh = Number((b.energy_kwh + Number(r.energy_kwh || 0)).toFixed(3)); b.cost_tl = Number((b.cost_tl + Number(r.cost_tl || 0)).toFixed(2)); b.sessions += 1; });
          const tier = demoState.spotPrice !== null ? "spot" : (demoState.tariffTier || "standard");
          const rate = demoState.spotPrice !== null ? demoState.spotPrice : (demoState.tariffRate || 3.2);
          return new Response(JSON.stringify({
            tariff_tier: tier,
            tariff_rate_per_kwh: rate,
            total_energy_kwh: Number(demoState.energyKwh.toFixed(3)),
            total_session_cost_tl: Number(totalCost.toFixed(2)),
            estimated_cost_saved_tl: Number(demoState.costSavedTl.toFixed(2)),
            projected_monthly_savings_tl: Number((demoState.costSavedTl * 30).toFixed(2)), co2_avoided_kg: Number((demoState.energyKwh * 0.42).toFixed(2)), co2_avoided_trees_eq: Number((demoState.energyKwh * 0.42 / 21.0).toFixed(3)), managed_power_kw: Number((demoState.baseLoadA * 400 * 1.732 / 1000).toFixed(2)), managed_total_a: Number((demoState.baseLoadA || 0).toFixed(2)), bess_discharge_a: Number((demoState.bessA || 0).toFixed(2)), bess_soc_pct: Number((demoState.bessSoc || 80).toFixed(1)), solar_generation_a: Number((demoState.solarA || 0).toFixed(2)), voltage_v: Number((demoState.voltageV || 400).toFixed(1)), transformer_temp_c: Number((demoState.tempC || 45).toFixed(1)), frequency_hz: Number((50 - Math.max(0, (400 - demoState.voltageV) * 0.005)).toFixed(2)), power_factor: 0.98, headroom_a: Number(Math.max(0, H.demoNaturalLimit(demoState) - (demoState.baseLoadA || 0)).toFixed(2)), peak_shaved_a: Number((demoState.peakShavedA || 0).toFixed(2)), per_evse: perEvse,
          }), { status: 200 });
        }
        if (url === "/api/fleet/profiles") { return new Response(JSON.stringify({ site_name: "Istanbul Aydin Univ. Campus Feeder (Real Meter Profile)", ev_fleet: { "evse-1": { vehicle: "Togg T10X LR", battery_kwh: 88.5, phases: 3, initial_soc_pct: 24.0 }, "evse-2": { vehicle: "Tesla Model 3", battery_kwh: 60.0, phases: 3, initial_soc_pct: 38.0 }, "evse-3": { vehicle: "Renault Zoe R135", battery_kwh: 52.0, phases: 3, initial_soc_pct: 54.0 }, "evse-4": { vehicle: "BYD Atto 3", battery_kwh: 60.4, phases: 1, initial_soc_pct: 46.0 } }, catalog: (typeof window !== "undefined" && window.EV_VEHICLE_CATALOG) ? window.EV_VEHICLE_CATALOG : {} }), { status: 200 }); }
        if (url === "/api/datasets") { return new Response(JSON.stringify({ co2_factor_kg_per_kwh: 0.42, tariff_reference: "EPDK 3-Time ToU (TR)", datasets: [{ id: "istanbul_campus", name: "Istanbul Aydin Univ. Campus Feeder (24h)", file: "data/istanbul_campus_dataset.json" }, { id: "uci_kaggle_24h", name: "UCI / Kaggle Electric Power + Solar Plant 1 (24h)", file: "data/uci_kaggle_24h.json" }, { id: "smart_home_24h", name: "Kaggle Smart Home + Weather PV Cluster (24h)", file: "data/smart_home_24h.json" }] }), { status: 200 }); }
        if (url.startsWith("/api/datasets/")) { return new Response(JSON.stringify(H.demoDatasetDetail(decodeURIComponent(url.split("/")[3] || ""), { istanbul_campus: CAMPUS_DATASET, uci_kaggle_24h: UCI_KAGGLE_DATASET, smart_home_24h: SMART_HOME_DATASET })), { status: 200 }); }
        if (url === "/api/ocpp/logs") {
          if (opts.method === "DELETE") { demoState.ocppLog = []; return new Response(JSON.stringify({ cleared: true }), { status: 200 }); }
          return new Response(JSON.stringify(demoState.ocppLog.slice(0, 25)), { status: 200 });
        }
        if (url.endsWith("/reset")) {
          const id = decodeURIComponent(url.split("/")[3] || ""), rt = new URLSearchParams(url.split("?")[1] || "").get("reset_type") || "Soft", ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) { ev.status = ev.connected_vehicle ? "charging" : "idle"; ev.allocated_limit_a = 32; addAlert("warning", id, `OCPP 1.6J Reset (${rt}) accepted.`); }
          const resetCmd = { action: "Reset", type: rt };
          demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "Reset", payload: resetCmd }); demoState.ocppLog = demoState.ocppLog.slice(0, 25);
          return jsonOk({ status: "Accepted", ocpp: resetCmd });
        }
        if (url.startsWith("/api/evse/") && url.endsWith("/ocpp")) { const id = decodeURIComponent(url.split("/")[3] || ""), row = demoState.ocppLog.find((l) => l.evse_id === id); return jsonOk(row ? row.payload : { evse_id: id, status: "no_command_dispatched_yet" }); }
        if (url === "/api/mode") { if (!["equal", "soc_priority"].includes(body.mode)) return new Response(JSON.stringify({ detail: "Invalid allocation mode" }), { status: 422 }); demoState.mode = body.mode; addAlert("info", "operator", `Allocation mode switched to ${String(body.mode).toUpperCase()}.`); }
        if (url === "/api/sim/base-load") { if (demoState.scenario === "real_data_replay") demoState.scenario = "daytime_peak"; demoState.baseLoadA = H.demoClampNumber(body.base_load_a, 5.0, 95.0, 45.0, 1); addAlert("info", "operator", `Building base load adjusted to ${demoState.baseLoadA.toFixed(1)} A.`); return jsonOk({ base_load_a: demoState.baseLoadA }); }
        if (url === "/api/sim/speed") { demoState.simSpeedMultiplier = H.demoClampNumber(body.speed_multiplier, 0.5, 10.0, 1.0); demoState.simPaused = Boolean(body.paused); addAlert("info", "simulator", `Simulation speed set to ${demoState.simSpeedMultiplier.toFixed(1)}x (${demoState.simPaused ? "paused" : "running"}).`); return jsonOk({ speed_multiplier: demoState.simSpeedMultiplier, paused: demoState.simPaused }); }
        if (url === "/api/reset-demo") {
          Object.assign(demoState, { alerts: [], energyKwh: 0, costSavedTl: 0, peakShavedA: 0, nightUtilizationPct: 0, solarA: 0, bessA: 0, tempC: 45, spotPrice: null, agentCapA: null, adminOverride: false, cycles: 0, agentLog: [], agentOutcomes: [], lastSnapshot: null, aiPlanApplied: false });
          demoState.evses.forEach((e) => { e.manual_cap_a = null; });
          addAlert("info", "operator", "Demo KPIs, DER offsets, and alert feed reset.");
        }
        if (url.startsWith("/api/evse/") && url.includes("/cap")) {
          const capRes = H.applyDemoEvseCap(demoState, url, addAlert);
          return new Response(JSON.stringify(capRes.body), { status: capRes.status });
        }
        if (url === "/api/derating") { demoState.tempC = H.demoClampNumber(body.transformer_temp_c, 20.0, 105.0, 45.0); const eff = H.demoNaturalLimit(demoState); addAlert(demoState.tempC > 65.0 ? "warning" : "info", "thermal-guard", `Transformer at ${demoState.tempC.toFixed(1)}°C — ${demoState.tempC > 65.0 ? "thermal derating active" : "nominal"} ${eff.toFixed(1)} A limit.`); return jsonOk({ transformer_temp_c: demoState.tempC, effective_feeder_limit_a: eff }); }
        if (url === "/api/grid/voltage") { demoState.voltageV = H.demoClampNumber(body.voltage_v, 360.0, 420.0, 400.0, 1); const eff = H.demoNaturalLimit(demoState), qs = demoState.voltageV < 380 ? "sag_derating" : demoState.voltageV > 415 ? "swell_warning" : "nominal"; addAlert(qs === "nominal" ? "info" : "warning", "grid-meter", demoState.voltageV < 380 ? `Under-voltage sag (${demoState.voltageV.toFixed(1)} V < 380 V): feeder derated to ${eff.toFixed(1)} A.` : demoState.voltageV > 415 ? `Grid voltage swell: ${demoState.voltageV.toFixed(1)} V (nominal 400 V).` : `Grid voltage set to ${demoState.voltageV.toFixed(1)} V (nominal).`); return jsonOk({ voltage_v: demoState.voltageV, effective_feeder_limit_a: eff, grid_quality_status: qs }); }
        if (url.includes("/fault")) {
          const id = decodeURIComponent(url.split("/")[3] || ""), active = url.includes("active=true"), ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) { ev.status = active ? "offline" : (ev.connected_vehicle ? "charging" : "idle"); if (active) { ev.current_a = 0; ev.power_kw = 0; } addAlert(active ? "critical" : "info", id, active ? `Ground-fault / contactor trip on ${id} — output cut to 0 A.` : `Fault cleared on ${id}; charger restored.`); }
          return jsonOk({ evse_id: id, fault_active: active });
        }
        if (url === "/api/solar") { demoState.solarA = H.demoClampNumber(body.solar_generation_a, 0.0, 40.0, 0.0, 1); addAlert("info", "solar-pv", `Solar PV self-consumption offset set to ${demoState.solarA.toFixed(1)} A.`); return jsonOk({ solar_generation_a: demoState.solarA }); }
        if (url === "/api/bess") { demoState.bessA = H.demoClampNumber(body.bess_discharge_a, 0.0, 20.0, 0.0, 1); if (body.bess_soc_pct != null) demoState.bessSoc = H.demoClampNumber(body.bess_soc_pct, 0.0, 100.0, demoState.bessSoc, 1); if (demoState.bessSoc == null) demoState.bessSoc = 80.0; addAlert("info", "bess", `Stationary BESS discharging ${demoState.bessA.toFixed(1)} A (SoC ${demoState.bessSoc.toFixed(1)}%).`); return jsonOk({ bess_discharge_a: demoState.bessA, bess_soc_pct: demoState.bessSoc }); }
        if (url.startsWith("/api/bess/auto")) { demoState.autoBessEnabled = url.includes("enabled=true"); addAlert("info", "bess", `Auto-BESS ${demoState.autoBessEnabled ? "enabled (solar capture + peak shaving)" : "disabled (manual mode)"}.`); return jsonOk({ auto_bess_enabled: demoState.autoBessEnabled }); }
        if (url.startsWith("/api/derating/auto")) { demoState.autoThermalEnabled = url.includes("enabled=true"); addAlert("info", "thermal", `Auto transformer thermal physics ${demoState.autoThermalEnabled ? "enabled" : "disabled"}.`); return jsonOk({ auto_thermal_enabled: demoState.autoThermalEnabled }); }
        if (url === "/api/phases/auto-balance") { const reassigned = {}; let idx = 0; demoState.evses.forEach((e) => { if (e.phases === 1) { reassigned[e.evse_id] = PHASES[idx % 3]; e.assigned_phase = PHASES[idx % 3]; idx += 1; } }); addAlert("info", "phase-monitor", `Auto-balanced 1-phase EVSEs across L1/L2/L3: ${Object.keys(reassigned).length ? JSON.stringify(reassigned) : "all 3-phase"}.`); return jsonOk({ reassigned }); }
        if (url === "/api/tariff/spot") { demoState.spotPrice = body.spot_price_tl == null ? null : H.demoClampNumber(body.spot_price_tl, 0.1, 25.0, 3.2, 2); const ep = H.demoEpdkTariffs(demoState); addAlert("info", "tariff", demoState.spotPrice === null ? "Restored automatic ToU tariff schedule." : `Dynamic spot tariff active: ${demoState.spotPrice.toFixed(2)} TL/kWh.`); if (typeof window.updateDashboard === "function") setTimeout(() => window.updateDashboard(stepDemo()), 0); return jsonOk({ tariff_tier: ep.active_tier, tariff_rate_per_kwh: ep.active_rate_tl_per_kwh }); }
        if (url === "/api/alerts" && opts.method === "DELETE") { demoState.alerts = []; return jsonOk({ status: "cleared" }); }
        if (url === "/api/dataset/replay") {
          const samples = Array.isArray(body && body.samples) ? body.samples.filter((s) => s && typeof s === "object" && !Array.isArray(s)) : [];
          if (!samples.length) return jsonOk({ status: "empty", count: 0 });
          demoState.customDataset = samples; demoState.datasetIdx = 0; demoState.scenario = "real_data_replay";
          addAlert("info", "dataset", `Replaying uploaded real meter CSV (${samples.length} rows).`);
          return jsonOk({ status: "replaying", count: samples.length });
        }
        if (url.startsWith("/api/dataset/preset")) {
          const name = new URLSearchParams(url.split("?")[1] || "").get("name") || "uci_kaggle_24h";
          const presetCounts = { uci_kaggle_24h: 12, smart_home_24h: 24, istanbul_campus: 24 };
          if (!presetCounts[name]) return new Response(JSON.stringify({ detail: `Unknown or empty dataset '${name}'` }), { status: 404 });
          demoState.presetDataset = name;
          demoState.customDataset = null; demoState.datasetIdx = 0; demoState.scenario = "real_data_replay";
          addAlert("info", "dataset", `Replaying real dataset '${name}' (${presetCounts[name]} intervals).`);
          return new Response(JSON.stringify({ status: "replaying", dataset: name, count: presetCounts[name] }), { status: 200 });
        }
        if (url.startsWith("/api/dataset/hour")) { const h = Math.max(0, Math.min(23, Number(new URLSearchParams(url.split("?")[1] || "").get("hour") || 12))); demoState.scenario = "real_data_replay"; demoState.datasetIdx = h; demoState.datasetHour = `${String(h).padStart(2, "0")}:00`; return new Response(JSON.stringify({ status: "scrubbed", hour: demoState.datasetHour, dataset_index: demoState.datasetIdx }), { status: 200 }); }
        if (url === "/api/scenario") {
          const sc = String(body.scenario || "").trim();
          if (!sc) return new Response(JSON.stringify({ detail: "scenario is required" }), { status: 400 });
          demoState.scenario = sc;
          demoState.scenarioStart = Date.now();
          demoState.stressStage = -1;
          if (sc === "real_data_replay") {
            demoState.customDataset = null;
            demoState.datasetIdx = 0;
            addAlert("info", "dataset", "Replaying Istanbul Campus 24h real meter dataset.");
          }
          if (sc === "off_peak_night") { demoState.baseLoadA = 20; [[0, 25], [1, 40]].forEach(([i, soc]) => { demoState.evses[i].connected_vehicle = true; demoState.evses[i].soc_pct = soc; }); [2, 3].forEach((i) => { archiveSessionIfNeeded(demoState.evses[i]); demoState.evses[i].connected_vehicle = false; }); addAlert("info", "scenario", "Off-Peak Night activated: 20 A base, 2 EVs @ full 32 A (84 A total)."); }
          if (sc === "daytime_peak") { demoState.baseLoadA = 45; [[0, 30], [1, 45], [2, 60]].forEach(([i, soc]) => { demoState.evses[i].connected_vehicle = true; demoState.evses[i].soc_pct = soc; }); archiveSessionIfNeeded(demoState.evses[3]); demoState.evses[3].connected_vehicle = false; addAlert("info", "scenario", "Campus Daytime Peak activated: 45 A base, 3 EVs (Unmanaged = 141 A Trip)."); }
          if (sc === "hvac_surge") { demoState.baseLoadA = 60; [[0, 30], [1, 50], [2, 70]].forEach(([i, soc]) => { demoState.evses[i].connected_vehicle = true; demoState.evses[i].soc_pct = soc; }); archiveSessionIfNeeded(demoState.evses[3]); demoState.evses[3].connected_vehicle = false; addAlert("critical", "scenario", "Peak + HVAC Surge activated: 60 A base, 3 EVs (13 A safe throttle)."); }
          if (sc === "floor_6a_test") { demoState.baseLoadA = 80; [20, 45, 70, 88].forEach((soc, i) => { demoState.evses[i].connected_vehicle = true; demoState.evses[i].soc_pct = soc; }); addAlert("warning", "scenario", "6 A IEC Floor Test: 80 A base + 4 EVs -> highest-SoC EVSE paused."); }
          if (sc === "daily_24h_cycle") addAlert("info", "daily-cycle", "Started 24-Hour Accelerated Daily Cycle.");
        }
        if (url.endsWith("/remote-start")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id); if (ev) { ev.connected_vehicle = true; if (ev.status === "idle") ev.status = "charging"; if (body && body.initial_soc != null) ev.soc_pct = H.demoClampNumber(body.initial_soc, 5.0, 95.0, ev.soc_pct, 1); } const ocpp = { action: "RemoteStartTransaction", connectorId: body.connectorId || 1, idTag: body.idTag || "RFID-DEMO-01", vehicleModel: body.vehicle_model || null }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: ocpp.action, payload: ocpp }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); addAlert("info", id, `OCPP 1.6J RemoteStartTransaction accepted (idTag=${ocpp.idTag}${ocpp.vehicleModel ? ", model=" + ocpp.vehicleModel : ""}).`); return jsonOk({ status: "Accepted", ocpp }); }
        if (url.endsWith("/remote-stop")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id); if (ev) { archiveSessionIfNeeded(ev); ev.connected_vehicle = false; if (["charging", "paused_by_lb", "full"].includes(ev.status)) ev.status = "idle"; ev.current_a = 0; ev.power_kw = 0; } const ocpp = { action: "RemoteStopTransaction", transactionId: 1 }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: ocpp.action, payload: ocpp }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); addAlert("info", id, "OCPP 1.6J RemoteStopTransaction accepted."); return jsonOk({ status: "Accepted", ocpp }); }
        if (url.endsWith("/trigger-meter")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id), meter = { requestedMessage: "MeterValues", current_a: ev ? Math.round(ev.current_a * 100) / 100 : 0, power_kw: ev ? Math.round(ev.power_kw * 100) / 100 : 0, soc_pct: ev ? Math.round(ev.soc_pct * 10) / 10 : 0, voltage_v: Math.round(((demoState.voltageV || 400) + Number.EPSILON) * 10) / 10 }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "TriggerMessage", payload: { action: "TriggerMessage", ...meter } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, meter }); }
                 if (url.endsWith("/get-config")) { const id = decodeURIComponent(url.split("/")[3] || ""), configuration = { MeterValueSampleInterval: 2, NumberOfConnectors: 1, ChargeProfileMaxStackLevel: 3, SupportedFeatureProfiles: "Core,SmartCharging,RemoteTrigger" }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "GetConfiguration", payload: { action: "GetConfiguration", configurationKey: configuration } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, configuration }); }
        if (url.startsWith("/api/evses/bulk")) { const plug = url.includes("action=plug"); demoState.evses.forEach((e) => { if (!plug) archiveSessionIfNeeded(e); e.connected_vehicle = plug; }); addAlert("info", "fleet", `Bulk fleet action '${plug ? "plug" : "unplug"}' applied to all ${demoState.evses.length} EVSEs.`); return jsonOk({ action: plug ? "plug" : "unplug", evse_count: demoState.evses.length }); }
        if (url.includes("/availability")) { const id = decodeURIComponent(url.split("/")[3] || ""), type = url.toLowerCase().includes("inoperative") ? "Inoperative" : "Operative", inop = type === "Inoperative", ev = demoState.evses.find((x) => x.evse_id === id); if (ev) { ev.status = inop ? "offline" : (ev.connected_vehicle ? "charging" : "idle"); if (inop) { ev.current_a = 0; ev.power_kw = 0; } } demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "ChangeAvailability", payload: { action: "ChangeAvailability", connectorId: 1, type } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, type }); }
        if (url === "/api/snapshot") { return new Response(JSON.stringify(stepDemo()), { status: 200 }); }
        if (url === "/api/config") { if (opts.method === "POST") { if (body.safety_margin_a != null) demoState.safetyMarginA = H.demoClampNumber(body.safety_margin_a, 0.5, 15.0, 1.0, 2);
 if (body.tariff_rates) demoState.tariffRates = H.applyDemoTariffUpdate(demoState.tariffRates, body.tariff_rates); addAlert("info", "config", "Site configuration updated."); } return new Response(JSON.stringify(H.demoConfig(demoState)), { status: 200 }); }
        if (url === "/api/health/ready") { return jsonOk({ status: "ok", version: DEMO_VERSION, environment: "demo", checks: { database: true, mqtt: true, mqtt_required: false, control_loop: true, control_loop_age_s: 0.0, uptime_s: Number((demoState.cycles * 2).toFixed(1)), total_cycles: demoState.cycles, transformer_temp_c: Number((demoState.tempC || 45).toFixed(1)), voltage_v: Number((demoState.voltageV || 400).toFixed(1)), effective_feeder_limit_a: H.demoNaturalLimit(demoState), managed_total_a: Number((demoState.baseLoadA || 0).toFixed(2)), base_load_a: Number((demoState.baseLoadA || 0).toFixed(2)), headroom_a: Number(Math.max(0, H.demoNaturalLimit(demoState) - (demoState.baseLoadA || 0)).toFixed(2)) } }); }
        if (url === "/api/system/backups" && opts.method !== "POST") { return jsonOk({ configured: false, directory: null, backups: [] }); }
        if (url.startsWith("/api/system/backup") && opts.method === "POST") { return new Response(JSON.stringify({ detail: "GRIDBALANCE_BACKUP_DIR is not configured; set it to enable backups." }), { status: 400 }); }
        if (url === "/api/health") { return new Response(JSON.stringify({ status: "ok", version: DEMO_VERSION, environment: "demo", database_ok: true, mqtt_connected: true, total_cycles: demoState.cycles, active_evses: demoState.evses.filter((e) => e.connected_vehicle).length, ready_ev_count: demoState.evses.filter((e) => e.connected_vehicle && Number(e.soc_pct || 0) >= Number(e.target_soc_pct || 80)).length, active_scenario: demoState.scenario, dataset_hour: demoState.datasetHour || null, feeder_limit_a: demoState.feederLimitA || 100.0, uptime_s: Number((demoState.cycles * 2) || 0), control_loop_age_s: 0.0, grid_quality_status: demoState.voltageV < 380 ? "sag_derating" : demoState.voltageV > 415 ? "swell_warning" : "nominal", frequency_hz: Number((50 - Math.max(0, (400 - demoState.voltageV) * 0.005)).toFixed(2)), power_factor: 0.98, transformer_temp_c: Number((demoState.tempC || 45).toFixed(1)), voltage_v: Number((demoState.voltageV || 400).toFixed(1)), active_chargers: demoState.evses.filter((e) => e.status === "charging").length, bess_soc_pct: Number((demoState.bessSoc || 80).toFixed(1)), effective_feeder_limit_a: H.demoNaturalLimit(demoState), managed_total_a: Number((demoState.baseLoadA || 0).toFixed(2)), base_load_a: Number((demoState.baseLoadA || 0).toFixed(2)), headroom_a: Number(Math.max(0, H.demoNaturalLimit(demoState) - (demoState.baseLoadA || 0)).toFixed(2)), solar_generation_a: Number((demoState.solarA || 0).toFixed(2)), bess_discharge_a: Number((demoState.bessA || 0).toFixed(2)), v2g_total_a: Number((demoState.evses || []).reduce((s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0), 0).toFixed(2)) }), { status: 200 }); }
        if (url === "/api/health/live") { return new Response(JSON.stringify({ status: "alive", version: DEMO_VERSION, environment: "demo", mqtt_connected: true, timestamp: new Date().toISOString(), uptime_s: Number((demoState.cycles * 2) || 0), control_loop_age_s: 0.0, grid_quality_status: demoState.voltageV < 380 ? "sag_derating" : demoState.voltageV > 415 ? "swell_warning" : "nominal", frequency_hz: Number((50 - Math.max(0, (400 - demoState.voltageV) * 0.005)).toFixed(2)), power_factor: 0.98, transformer_temp_c: Number((demoState.tempC || 45).toFixed(1)), voltage_v: Number((demoState.voltageV || 400).toFixed(1)), active_chargers: demoState.evses.filter((e) => e.status === "charging").length, bess_soc_pct: Number((demoState.bessSoc || 80).toFixed(1)), effective_feeder_limit_a: H.demoNaturalLimit(demoState), managed_total_a: Number((demoState.baseLoadA || 0).toFixed(2)), base_load_a: Number((demoState.baseLoadA || 0).toFixed(2)), headroom_a: Number(Math.max(0, H.demoNaturalLimit(demoState) - (demoState.baseLoadA || 0)).toFixed(2)), solar_generation_a: Number((demoState.solarA || 0).toFixed(2)), bess_discharge_a: Number((demoState.bessA || 0).toFixed(2)), v2g_total_a: Number((demoState.evses || []).reduce((s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0), 0).toFixed(2)) }), { status: 200 }); }
        if (url === "/api/system/version") { return new Response(JSON.stringify({ version: DEMO_VERSION, python: "3.12", environment: "demo" }), { status: 200 }); }
        if (url === "/api/leader" || url === "/api/system/leader" || url === "/api/leadership" || url === "/api/leader/status") { return jsonOk({ enabled: true, status: "leader", is_leader: true, instance_id: "demo-node", leader_instance_id: "demo-node", current_leader: "demo-node", leader: "demo-node", lease_seconds: 10, leader_elected: true }); }
        if (url === "/api/leader/acquire" || url === "/api/system/leader/acquire") { return jsonOk({ status: "acquired", is_leader: true }); }
        if (url === "/api/leader/release" || url === "/api/system/leader/release") { return jsonOk({ status: "released", is_leader: false }); }
        if (url === "/api/export/ocpp") { return new Response(JSON.stringify({ version: DEMO_VERSION, count: demoState.ocppLog.length, logs: demoState.ocppLog }), { status: 200 }); }
        if (url === "/api/export/config") { return new Response(JSON.stringify(H.demoConfig(demoState, DEMO_VERSION)), { status: 200 }); }
        if (url === "/api/forecast") { return new Response(JSON.stringify(H.demoForecast(demoState, demoState.lastSnapshot || stepDemo())), { status: 200 }); }
        if (url === "/api/analytics") { return jsonOk(H.demoAnalytics(demoState, demoState.lastSnapshot || stepDemo())); }
        if (url === "/api/analytics/efficiency") { const ef = H.demoEfficiency(demoState, demoState.lastSnapshot || stepDemo()); return new Response(JSON.stringify({ version: DEMO_VERSION, peak_shaving_kw: ef.peak_shaving_kw, load_factor_pct: ef.load_factor_pct, solar_share_pct: ef.solar_share_pct, epdk_peak_savings_pct: ef.epdk_peak_savings_pct, co2_avoided_kg: ef.co2_avoided_kg, co2_avoided_trees_eq: ef.co2_avoided_trees_eq, total_energy_kwh: ef.total_energy_kwh, estimated_cost_saved_tl: ef.estimated_cost_saved_tl, peak_shaved_a: ef.peak_shaved_a, managed_total_a: ef.managed_total_a, headroom_a: ef.headroom_a }), { status: 200 }); }
        if (url === "/api/system/overview") { const ov = H.demoOverview(demoState, demoState.lastSnapshot || stepDemo(), DEMO_VERSION); return new Response(JSON.stringify({ version: DEMO_VERSION, environment: "demo", health_status: ov.health_status, active_scenario: ov.active_scenario, dataset_hour: ov.dataset_hour, epdk_active_tier: ov.epdk_active_tier, epdk_rate_tl_per_kwh: ov.epdk_rate_tl_per_kwh, peak_shaving_kw: ov.peak_shaving_kw, solar_share_pct: ov.solar_share_pct, solar_generation_a: ov.solar_generation_a, bess_discharge_a: ov.bess_discharge_a, bess_soc_pct: ov.bess_soc_pct, net_base_load_a: ov.net_base_load_a, avg_soc_pct: ov.avg_soc_pct, ready_evs: ov.ready_evs, total_energy_kwh: ov.total_energy_kwh, exceedance_pct: ov.exceedance_pct, co2_avoided_kg: ov.co2_avoided_kg, co2_avoided_trees_eq: ov.co2_avoided_trees_eq, estimated_cost_saved_tl: ov.estimated_cost_saved_tl, managed_power_kw: ov.managed_power_kw, managed_total_a: ov.managed_total_a, base_load_a: ov.base_load_a, effective_feeder_limit_a: ov.effective_feeder_limit_a, v2g_total_a: ov.v2g_total_a, unmanaged_power_kw: ov.unmanaged_power_kw, headroom_a: ov.headroom_a, phase_loads_a: ov.phase_loads_a, auto_bess_enabled: ov.auto_bess_enabled, auto_thermal_enabled: ov.auto_thermal_enabled, admin_override: ov.admin_override, agent_apply_count: ov.agent_apply_count, agent_insight_count: ov.agent_insight_count, peak_shaved_a: ov.peak_shaved_a, safety_margin_a: ov.safety_margin_a, phase_imbalance_a: ov.phase_imbalance_a, mqtt_connected: ov.mqtt_connected, agent_mode: ov.agent_mode, transformer_temp_c: ov.transformer_temp_c, voltage_v: ov.voltage_v, frequency_hz: ov.frequency_hz, power_factor: ov.power_factor }), { status: 200 }); }
        if (url === "/api/system/endpoints") { return new Response(JSON.stringify({ version: DEMO_VERSION, architecture: "4-Tier IoT (Edge <-> MQTT v5 <-> FastAPI <-> Web UI)", agent: "AI Ops Agent (rule-based, explainable, guardrailed)", endpoints: ["/api/health", "/api/health/live", "/api/health/ready", "/api/summary", "/api/system/overview", "/api/system/version", "/api/system/endpoints", "/api/system/kpis", "/api/system/report", "/api/system/timeline", "/api/tariffs/epdk", "/api/solar/forecast", "/api/datasets", "/api/fleet/profiles", "/api/analytics/efficiency", "/api/benchmark", "/api/audit/verify", "/api/ai/model", "/api/ai/forecast", "/api/ai/plan", "/api/ai/apply", "/api/sites", "/api/evse/{evse_id}/ocpp201", "/api/evse/{evse_id}/ocpp201/boot-notification", "/api/evse/{evse_id}/ocpp201/heartbeat", "/api/evse/{evse_id}/ocpp201/status-notification", "/api/evse/{evse_id}/ocpp201/security-event", "/api/evse/{evse_id}/ocpp201/transaction-event", "/api/evse/{evse_id}/ocpp201/get-variables", "/api/evse/{evse_id}/ocpp201/set-variables", "/api/evse/{evse_id}/ocpp201/notify-report", "/api/export/csv", "/api/export/audit", "/api/export/ocpp", "/api/export/config", "/api/agent/status", "/api/agent/run", "/api/agent/apply", "/api/agent/autonomy", "/api/agent/cap", "/api/agent/override", "/api/agent/whatif", "/api/agent/ask", "/api/agent/dismiss", "/api/agent/memory", "/api/agent/log", "/api/agent/insights", "/api/agent/suggestions", "/api/agent/capabilities", "/api/system/backup", "/api/system/backups", "/api/system/backup/offsite", "/api/system/backup/s3", "/api/system/backup/sync", "/api/system/backups/sync", "/api/system/backup/upload", "/metrics"] }), { status: 200 }); }
        if (url === "/api/system/kpis") { const kp = H.demoKpis(demoState.lastSnapshot || stepDemo(), DEMO_VERSION); return new Response(JSON.stringify({ version: DEMO_VERSION, targets: kp.targets, measured: kp.measured, all_targets_met: kp.all_targets_met }), { status: 200 }); }
        if (url === "/api/system/report") { const snap = demoState.lastSnapshot || stepDemo(); return new Response(JSON.stringify({ version: DEMO_VERSION, overview: H.demoOverview(demoState, snap, DEMO_VERSION), kpis: H.demoKpis(snap, DEMO_VERSION), epdk_tariffs: H.demoEpdkTariffs(demoState), solar_forecast: H.demoSolarForecast(demoState, CAMPUS_DATASET), efficiency: H.demoEfficiency(demoState, snap, DEMO_VERSION) }), { status: 200 }); }
        if (url === "/api/system/timeline") { const tl = H.demoTimeline(demoState, CAMPUS_DATASET, DEMO_VERSION); return new Response(JSON.stringify({ version: DEMO_VERSION, count: tl.count, timeline: tl.timeline }), { status: 200 }); }
        if (url === "/api/summary") { const sm = H.demoSummary(demoState, demoState.lastSnapshot || stepDemo(), DEMO_VERSION); return new Response(JSON.stringify({ version: DEMO_VERSION, active_scenario: sm.active_scenario, dataset_hour: sm.dataset_hour, allocation_mode: sm.allocation_mode, feeder_limit_a: sm.feeder_limit_a, effective_feeder_limit_a: sm.effective_feeder_limit_a, managed_total_a: sm.managed_total_a, base_load_a: sm.base_load_a, headroom_a: sm.headroom_a, v2g_total_a: sm.v2g_total_a, managed_power_kw: sm.managed_power_kw, unmanaged_power_kw: sm.unmanaged_power_kw, solar_kw: sm.solar_kw, solar_generation_a: sm.solar_generation_a, bess_discharge_a: sm.bess_discharge_a, bess_soc_pct: sm.bess_soc_pct, net_base_load_a: sm.net_base_load_a, net_base_kw: sm.net_base_kw, solar_share_pct: sm.solar_share_pct, avg_soc_pct: sm.avg_soc_pct, ready_evs: sm.ready_evs, exceedance_pct: sm.exceedance_pct, co2_avoided_kg: sm.co2_avoided_kg, co2_avoided_trees_eq: sm.co2_avoided_trees_eq, peak_shaving_kw: sm.peak_shaving_kw, peak_shaved_a: sm.peak_shaved_a, grid_co2_kg_per_kwh: 0.42, estimated_cost_saved_tl: sm.estimated_cost_saved_tl, active_chargers: sm.active_chargers, tariff_tier: sm.tariff_tier, tariff_rate_per_kwh: sm.tariff_rate_per_kwh, total_energy_kwh: sm.total_energy_kwh, phase_loads_a: sm.phase_loads_a, auto_bess_enabled: sm.auto_bess_enabled, auto_thermal_enabled: sm.auto_thermal_enabled, phase_imbalance_a: sm.phase_imbalance_a, mqtt_connected: sm.mqtt_connected, agent_mode: sm.agent_mode, agent_apply_count: sm.agent_apply_count, agent_insight_count: sm.agent_insight_count, transformer_temp_c: sm.transformer_temp_c, voltage_v: sm.voltage_v, frequency_hz: sm.frequency_hz, power_factor: sm.power_factor }), { status: 200 }); }
        if (url === "/api/solar/forecast") { const sf = H.demoSolarForecast(demoState, CAMPUS_DATASET); return new Response(JSON.stringify({ peak_solar_hour: sf.peak_solar_hour, peak_solar_a: sf.peak_solar_a, peak_solar_kw: sf.peak_solar_kw, total_solar_kwh_24h: sf.total_solar_kwh_24h, next_intervals: sf.next_intervals }), { status: 200 }); }
        if (url === "/api/tariffs/epdk") { const ep = H.demoEpdkTariffs(demoState); return new Response(JSON.stringify({ reference: ep.reference, co2_factor_kg_per_kwh: ep.co2_factor_kg_per_kwh, active_tier: ep.active_tier, active_rate_tl_per_kwh: ep.active_rate_tl_per_kwh, peak_vs_off_peak_savings_pct: ep.peak_vs_off_peak_savings_pct, windows: ep.windows }), { status: 200 }); }
        if (url === "/api/benchmark") { return new Response(JSON.stringify({ version: DEMO_VERSION, overall_status: "PASS", checks: { exceedance_zero: true, latency_under_2s: true, lwt_under_6s: true }, kpis: { exceedance_pct: 0.0, exceedance_count: 0, total_cycles: demoState.cycles, last_throttle_latency_ms: 0.4, avg_throttle_latency_ms: 0.4, night_utilization_pct: 100.0, last_offline_recovery_s: null } }), { status: 200 }); }
        if (url === "/api/export/audit") { const snap = demoState.lastSnapshot || stepDemo(); return new Response(JSON.stringify({ generated_at: new Date().toISOString(), site_config: { site_id: demoState.activeSiteId || "site1", feeder_limit_a: demoState.feederLimitA || 100.0, effective_feeder_limit_a: Number(((demoState.lastSnapshot && demoState.lastSnapshot.effective_feeder_limit_a) || H.demoNaturalLimit(demoState)).toFixed(1)), safety_margin_a: demoState.safetyMarginA || 1.0, allocation_mode: demoState.mode, tariff_rates: (demoState.tariffRates || { off_peak: 1.85, standard: 3.2, peak: 4.9 }) }, analytics: H.demoAnalytics(demoState, snap), audit_chain_integrity: { valid: true, entries_checked: (demoState.alerts || []).length, head_hash: "demo-sha256-chain", broken_index: null, broken_id: null }, recent_alerts: (demoState.alerts || []).slice(0, 25), sessions: (typeof buildSessionsList === "function" ? buildSessionsList("/api/sessions") : []).slice(0, 50), last_ocpp_commands: (demoState.ocppLog || []).reduce((acc, l) => { if (l && l.evse_id && !Object.prototype.hasOwnProperty.call(acc, l.evse_id)) acc[l.evse_id] = l.payload; return acc; }, {}) }), { status: 200 }); }
        if (url === "/api/audit/verify") { return new Response(JSON.stringify({ valid: true, entries_checked: demoState.alerts.length, head_hash: "demo-sha256-chain", broken_index: null, broken_id: null }), { status: 200 }); }
        if (url === "/api/schema/migrations") { return new Response(JSON.stringify({ count: 6, migrations: [{ version: 1, name: "001_session_cost_tl" }, { version: 2, name: "002_audit_hash_chain" }, { version: 3, name: "003_sites_registry" }, { version: 4, name: "004_agent_outcomes" }, { version: 5, name: "005_rate_limit_windows" }, { version: 6, name: "006_leader_election" }] }), { status: 200 }); }
        if (url === "/api/auth/login") { return new Response(JSON.stringify({ access_token: "demo-jwt-token", token_type: "Bearer", username: (body && body.username) || "demo-admin", role: "admin", expires_in: 3600 }), { status: 200 }); }
        if (url === "/api/auth/me") { return new Response(JSON.stringify({ username: "demo-admin", role: "admin", auth_mode: "demo" }), { status: 200 }); }
        if (url.includes("/sites/") && url.endsWith("/activate")) { const id = decodeURIComponent(url.split("/")[3] || ""); if (!["site1", "site2"].includes(id)) return new Response(JSON.stringify({ detail: "Site not found" }), { status: 404 }); const site = H.activateDemoSite(demoState, id, addAlert); if (typeof window.updateDashboard === "function") setTimeout(() => window.updateDashboard(stepDemo()), 0); return new Response(JSON.stringify({ status: "activated", active_site_id: id, feeder_limit_a: site.feeder_limit_a }), { status: 200 }); }
        if (url.endsWith("/unlock") || url.endsWith("/clear-cache")) { const id = decodeURIComponent(url.split("/")[3] || ""), unlock = url.endsWith("/unlock"); if (unlock) { const ev = demoState.evses.find((x) => x.evse_id === id); if (ev) { archiveSessionIfNeeded(ev); ev.connected_vehicle = false; } } demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: unlock ? "UnlockConnector" : "ClearCache", payload: unlock ? { action: "UnlockConnector", connectorId: 1 } : { action: "ClearCache", status: "Accepted" } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk(unlock ? { status: "Unlocked", evse_id: id, connectorId: 1 } : { status: "Accepted", evse_id: id }); }
        if (url.endsWith("/ocpp201")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id); if (!ev) return new Response(JSON.stringify({ detail: `EVSE '${id}' not found` }), { status: 404 }); const lc = demoState.ocppLog.find((l) => l.evse_id === id); return new Response(JSON.stringify({ protocol: "ocpp2.0.1", evse_id: id, chargingStation: { model: "GridBalance-AC32", vendorName: "GridBalance-IoT", firmwareVersion: "v3.32.0" }, variables: { MaxCurrentA: ev.allocated_limit_a, ChargingRateUnit: "A", Phases: ev.phases, AssignedPhase: ev.assigned_phase, V2GEnabled: ev.v2g_enabled, SoCPct: ev.soc_pct, TargetSoCPct: ev.target_soc_pct, ConnectedVehicle: ev.connected_vehicle }, last_command: lc ? lc.payload : null }), { status: 200 }); }
        if (url.endsWith("/ocpp201/security-event")) { const id = decodeURIComponent(url.split("/")[3] || ""), p = { type: "FirmwareUpdated", techInfo: "OCPP 2.0.1 TLS 1.3 security verification" }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "SecurityEventNotification", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); addAlert("info", id, "OCPP 2.0.1 SecurityEvent (FirmwareUpdated) verified."); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        if (url.endsWith("/ocpp201/transaction-event")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id), p = { eventType: "Updated", triggerReason: "MeterValuePeriodic", current_a: ev ? ev.current_a : 0, soc_pct: ev ? ev.soc_pct : 0 }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "TransactionEvent:Updated", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        if (url.endsWith("/ocpp201/get-variables")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id), p = { getVariableResult: [{ attributeStatus: "Accepted", variable: "MaxCurrentA", attributeValue: String(Number(ev ? ev.allocated_limit_a : 32.0).toFixed(1)) }, { attributeStatus: "Accepted", variable: "ChargingRateUnit", attributeValue: "A" }] }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "GetVariables", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        if (url.includes("/ocpp201/set-variables")) { const r = H.applyDemoOcppSetVariables(demoState, url, addAlert); return new Response(JSON.stringify(r.body), { status: r.status }); }
        if (url.endsWith("/ocpp201/notify-report")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id), p = { requestId: 1, seqNo: 0, reportData: [{ component: { name: "EVSE", evse: { id } }, variable: { name: "DeviceModelState" }, variableAttribute: [{ status: ev ? ev.status : "idle", allocatedLimitA: ev ? ev.allocated_limit_a : 32.0, currentA: ev ? ev.current_a : 0, phases: ev ? ev.phases : 3, assignedPhase: ev ? ev.assigned_phase : "L1", v2gEnabled: ev ? ev.v2g_enabled : false, socPct: ev ? ev.soc_pct : 0, firmwareVersion: "v3.28.0" }] }] }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "NotifyReport", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        if (url.endsWith("/ocpp201/boot-notification")) { const id = decodeURIComponent(url.split("/")[3] || ""), p = { reason: "PowerUp", interval: 10, currentTime: new Date().toISOString(), chargingStation: { model: "GridBalance-AC32", vendorName: "GridBalance-IoT", firmwareVersion: "v3.29.0", modem: { iccid: "TR-IST-001" } } }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "BootNotification", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); addAlert("info", id, "OCPP 2.0.1 BootNotification Accepted (interval=10s)."); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        if (url.endsWith("/ocpp201/heartbeat")) { const id = decodeURIComponent(url.split("/")[3] || ""), p = { currentTime: new Date().toISOString(), interval: 6 }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "Heartbeat", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        if (url.endsWith("/ocpp201/status-notification")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id), cs = ev && ev.status === "offline" ? "Faulted" : (ev && ev.connected_vehicle ? "Occupied" : "Available"), p = { timestamp: new Date().toISOString(), connectorStatus: cs, evseId: id, connectorId: 1 }; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "StatusNotification", payload: p }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); return jsonOk({ status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p }); }
        // actions: plug, unplug, disconnect, reconnect, set_phase, set_schedule, set_soc, set_v2g, set_priority, fault, clear_fault
        if (url.endsWith("/action")) { const id = decodeURIComponent(url.split("/")[3] || ""), ev = demoState.evses.find((x) => x.evse_id === id); if (!ev) return new Response(JSON.stringify({ detail: `Unknown EVSE ${id}` }), { status: 404 }); const sent = H.applyDemoEvseAction(ev, body, archiveSessionIfNeeded); addAlert("info", id, `Operator action '${body.action}' sent to ${id}.`); return jsonOk({ status: "sent", payload: sent }); }
        if ((opts.method === "POST" || opts.method === "DELETE") && typeof window.updateDashboard === "function") {
          setTimeout(() => window.updateDashboard(stepDemo()), 0);
        }
        return new Response(JSON.stringify(url === "/api/reset-demo" ? { status: "reset" } : url === "/api/mode" ? { allocation_mode: demoState.mode } : url === "/api/scenario" ? { scenario: demoState.scenario } : { status: "ok" }), { status: 200 });
      }
      return origFetch(url, opts);
    };

    window.stepDemo = stepDemo;
    window.startBrowserDemo = function () {
      const wsBadge = document.getElementById("ws-badge"); if (wsBadge) { wsBadge.textContent = typeof t === "function" && t("lang_code") === "tr" ? "Demo: Tarayıcı (2sn)" : "Demo: Browser (2s)"; wsBadge.className = "status-pill online"; }
      const mqttBadge = document.getElementById("mqtt-badge"); if (mqttBadge) { mqttBadge.textContent = typeof t === "function" && t("lang_code") === "tr" ? "MQTT v5: Çevrimiçi (Demo)" : "MQTT v5: Online (Demo)"; mqttBadge.className = "status-pill online"; }
      if (typeof updateDashboard === "function") updateDashboard(stepDemo());
      setInterval(() => { if (typeof updateDashboard === "function") updateDashboard(stepDemo()); }, 2000);
    };
  })();
}
