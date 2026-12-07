/**
 * Browser-side 2-second closed-loop simulator for static GitHub Pages hosting.
 * Activates automatically on *.github.io or ?demo=1 when no FastAPI backend is present.
 */
window.IS_STATIC_PAGES =
  location.hostname.endsWith("github.io") ||
  location.protocol === "file:" ||
  new URLSearchParams(location.search).get("demo") === "1";

if (window.IS_STATIC_PAGES) {
  (function () {
    const PHASES = ["L1", "L2", "L3"];
    const demoState = {
      mode: "equal",
      baseLoadA: 45.0,
      solarA: 0.0,
      bessA: 0.0,
      tempC: 45.0,
      spotPrice: null,
      scenario: "daytime_peak",
      scenarioStart: null,
      stressStage: -1,
      energyKwh: 0.0,
      costSavedTl: 0.0,
      cycles: 0,
      autoBessEnabled: false,
      autoThermalEnabled: false,
      ocppLog: [],
      telemetryHistory: [],
      completedSessions: [],
      alerts: [
        { id: "demo-1", severity: "info", source: "pages-sim", message: "Interactive GitHub Pages Demo active (2s browser closed-loop).", timestamp: new Date().toISOString() },
      ],
      evses: [
        { evse_id: "evse-1", status: "charging", current_a: 18.0, peak_a: 18.0, power_kw: 12.5, soc_pct: 32.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-2", status: "charging", current_a: 18.0, peak_a: 18.0, power_kw: 12.5, soc_pct: 46.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-3", status: "charging", current_a: 18.0, peak_a: 18.0, power_kw: 12.5, soc_pct: 61.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-4", status: "idle", current_a: 0.0, peak_a: 0.0, power_kw: 0.0, soc_pct: 50.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 32.0, connected_vehicle: false },
      ],
    };

    function evsePhases(e) {
      return e.phases === 3 ? PHASES : [e.assigned_phase || "L1"];
    }

    function computePowerKw(e, amps) {
      if (e.phases === 1) return Number((((400.0 / 1.7320508) * amps) / 1000.0).toFixed(2));
      return Number(((1.7320508 * 400.0 * amps) / 1000.0).toFixed(2));
    }

    function addAlert(severity, source, message) {
      demoState.alerts.unshift({
        id: Math.random().toString(36).slice(2, 8),
        severity,
        source,
        message,
        timestamp: new Date().toISOString(),
      });
      demoState.alerts = demoState.alerts.slice(0, 30);
    }

    function archiveSessionIfNeeded(e) {
      if (e.peak_a > 0) {
        demoState.completedSessions.unshift({
          session_id: `${e.evse_id}-${Math.random().toString(36).slice(2, 6)}`,
          evse_id: e.evse_id,
          energy_kwh: Number((demoState.energyKwh / 3).toFixed(3)),
          cost_tl: Number((demoState.energyKwh * 1.1).toFixed(2)),
          peak_current_a: e.peak_a,
          throttle_events: 1,
          status: "completed",
        });
        demoState.completedSessions = demoState.completedSessions.slice(0, 12);
        e.peak_a = 0.0;
      }
    }

    function stepDemo() {
      if (demoState.scenario === "stress_test_60s" && demoState.scenarioStart !== null) {
        const elapsed = (Date.now() - demoState.scenarioStart) / 1000;
        if (elapsed < 10 && demoState.stressStage !== 0) {
          demoState.stressStage = 0;
          demoState.baseLoadA = 45;
          demoState.evses.forEach((e) => { archiveSessionIfNeeded(e); e.connected_vehicle = false; });
          addAlert("info", "stress-test", "Stage 1 (0–10s): Building idle at 45 A base load.");
        } else if (elapsed >= 10 && elapsed < 30 && demoState.stressStage !== 1) {
          demoState.stressStage = 1;
          demoState.baseLoadA = 45;
          [0, 1, 2].forEach((i) => (demoState.evses[i].connected_vehicle = true));
          addAlert("warning", "stress-test", "Stage 2 (10–30s): 3 EVs plugged in (Unmanaged = 141 A Trip!).");
        } else if (elapsed >= 30 && elapsed < 45 && demoState.stressStage !== 2) {
          demoState.stressStage = 2;
          demoState.baseLoadA = 60;
          addAlert("critical", "stress-test", "Stage 3 (30–45s): HVAC Surge (60 A base; Unmanaged = 156 A Fault!).");
        } else if (elapsed >= 45 && elapsed < 60 && demoState.stressStage !== 3) {
          demoState.stressStage = 3;
          archiveSessionIfNeeded(demoState.evses[2]);
          demoState.evses[2].connected_vehicle = false;
          addAlert("info", "stress-test", "Stage 4 (45–60s): EVSE-3 unplugged; headroom redistributed.");
        } else if (elapsed >= 60 && demoState.stressStage !== 4) {
          demoState.stressStage = 4;
          addAlert("info", "stress-test", "60-Second Stress Test completed with 0 breaker trips!");
        }
      }

      if (demoState.scenario === "daily_24h_cycle" && demoState.scenarioStart) {
        const elapsed = (Date.now() - demoState.scenarioStart) / 1000;
        if (elapsed < 16 && demoState.stressStage !== 10) {
          demoState.stressStage = 10;
          demoState.solarA = 0;
          demoState.baseLoadA = 20;
          [0, 1].forEach((i) => (demoState.evses[i].connected_vehicle = true));
          demoState.evses[2].connected_vehicle = false;
          addAlert("info", "daily-cycle", "00:00–08:00 Night Off-Peak: 20 A base, 0 A Solar.");
        } else if (elapsed >= 16 && elapsed < 32 && demoState.stressStage !== 11) {
          demoState.stressStage = 11;
          demoState.solarA = 25;
          demoState.baseLoadA = 45;
          demoState.evses[2].connected_vehicle = true;
          addAlert("info", "daily-cycle", "08:00–16:00 Midday Solar: 45 A base, 25 A Solar PV.");
        } else if (elapsed >= 32 && elapsed < 48 && demoState.stressStage !== 12) {
          demoState.stressStage = 12;
          demoState.solarA = 0;
          demoState.baseLoadA = 60;
          addAlert("warning", "daily-cycle", "16:00–24:00 Evening Peak: 60 A base, 0 A Solar.");
        } else if (elapsed >= 48 && demoState.stressStage !== 13) {
          demoState.stressStage = 13;
          addAlert("info", "daily-cycle", "24-Hour Daily Cycle completed!");
        }
      }

      const CAMPUS_DATASET = [
        { hour: "00:00", base_load_a: 19.4, solar_a: 0.0, evs_connected: 2 }, { hour: "02:00", base_load_a: 17.8, solar_a: 0.0, evs_connected: 2 }, { hour: "04:00", base_load_a: 19.1, solar_a: 0.0, evs_connected: 2 }, { hour: "06:00", base_load_a: 28.4, solar_a: 1.8, evs_connected: 2 }, { hour: "08:00", base_load_a: 43.2, solar_a: 12.1, evs_connected: 3 }, { hour: "10:00", base_load_a: 52.1, solar_a: 22.3, evs_connected: 4 },
        { hour: "12:00", base_load_a: 58.3, solar_a: 27.4, evs_connected: 4 }, { hour: "14:00", base_load_a: 59.4, solar_a: 23.5, evs_connected: 3 }, { hour: "16:00", base_load_a: 63.5, solar_a: 11.4, evs_connected: 3 }, { hour: "17:00", base_load_a: 65.2, solar_a: 4.9, evs_connected: 3 }, { hour: "19:00", base_load_a: 57.4, solar_a: 0.0, evs_connected: 3 }, { hour: "21:00", base_load_a: 41.2, solar_a: 0.0, evs_connected: 2 }, { hour: "23:00", base_load_a: 24.3, solar_a: 0.0, evs_connected: 2 },
      ];
      const UCI_KAGGLE_DATASET = [
        { hour: "00:00", base_load_a: 16.5, solar_a: 0.0, evs_connected: 2 }, { hour: "04:00", base_load_a: 15.3, solar_a: 0.0, evs_connected: 2 }, { hour: "08:00", base_load_a: 46.2, solar_a: 10.8, evs_connected: 3 },
        { hour: "12:00", base_load_a: 60.7, solar_a: 26.8, evs_connected: 4 }, { hour: "16:00", base_load_a: 64.9, solar_a: 9.6, evs_connected: 3 }, { hour: "18:00", base_load_a: 73.0, solar_a: 1.2, evs_connected: 4 }, { hour: "22:00", base_load_a: 36.1, solar_a: 0.0, evs_connected: 2 },
      ];

      if (demoState.scenario === "real_data_replay") {
        const list = demoState.customDataset || (demoState.presetDataset === "uci_kaggle_24h" ? UCI_KAGGLE_DATASET : CAMPUS_DATASET);
        demoState.datasetIdx = (demoState.datasetIdx || 0) % list.length;
        const s = list[demoState.datasetIdx++];
        demoState.datasetHour = s.hour || null; demoState.baseLoadA = Number(s.base_load_a || 45); demoState.solarA = Number(s.solar_a || 0);
        const conn = Number(s.evs_connected || 3);
        demoState.evses.forEach((e, idx) => { if (idx < conn) e.connected_vehicle = true; else { archiveSessionIfNeeded(e); e.connected_vehicle = false; } });
      } else { demoState.datasetHour = null; }

      const vGrid = demoState.voltageV || 400.0;
      const thermalLimit = demoState.tempC <= 65 ? 100.0 : Math.max(60.0, 100.0 - (demoState.tempC - 65.0));
      const effLimit = vGrid < 380 ? Number(Math.max(60.0, thermalLimit * Math.max(0.75, vGrid / 400.0)).toFixed(1)) : thermalLimit;
      const gridQualityStatus = vGrid < 380 ? "sag_derating" : vGrid > 415 ? "swell_warning" : "nominal";
      if (demoState.autoBessEnabled) {
        if (demoState.solarA > demoState.baseLoadA) demoState.bessA = 0.0;
        else if (demoState.baseLoadA > 50.0) demoState.bessA = 15.0;
        else demoState.bessA = 0.0;
      }
      const v2gTotal = demoState.evses.reduce((s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0), 0);
      const netBase = Math.max(0, demoState.baseLoadA - demoState.solarA - demoState.bessA - v2gTotal);
      const headroom = Math.max(0, effLimit - netBase - 1.0);

      const eligible = demoState.evses.filter((e) => e.connected_vehicle && e.status !== "offline" && !(e.v2g_enabled && e.v2g_discharge_a > 0));
      const active = [...eligible];
      while (active.length > 0) {
        const overloaded = PHASES.find((p) => active.filter((e) => evsePhases(e).includes(p)).length * 6.0 > headroom + 1e-6);
        if (!overloaded) break;
        const onPhase = active.filter((e) => evsePhases(e).includes(overloaded)).sort((a, b) => b.soc_pct - a.soc_pct);
        const victim = onPhase[0];
        active.splice(active.indexOf(victim), 1);
        victim.allocated_limit_a = 0;
        victim.current_a = 0;
        victim.power_kw = 0;
        victim.status = "paused_by_lb";
      }

      const bmsCap = (soc) => (soc <= 80 ? 32.0 : Math.max(6.0, 32.0 - ((soc - 80) / 20) * 26.0));
      const caps = {};
      active.forEach((e) => (caps[e.evse_id] = bmsCap(e.soc_pct)));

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
          weights[e.evse_id] = demoState.mode === "equal" ? 1.0 : Math.max(1.0, (105 - e.soc_pct) * e.priority);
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
          e.status = "charging";
          e.current_a = 0;
          e.power_kw = 0;
        } else if (active.includes(e)) {
          const share = Math.floor(alloc[e.evse_id] * 10) / 10;
          e.status = "charging";
          e.allocated_limit_a = share;
          e.current_a = share;
          e.peak_a = Math.max(e.peak_a || 0, share);
          e.power_kw = computePowerKw(e, share);
          e.soc_pct = Math.min(100, Number((e.soc_pct + 0.05).toFixed(1)));
        }
      });

      const phaseLoads = {};
      PHASES.forEach((p) => {
        phaseLoads[p] = Number((netBase + demoState.evses.filter((e) => evsePhases(e).includes(p)).reduce((s, e) => s + e.current_a, 0)).toFixed(1));
      });
      const phaseImbalance = Number((Math.max(phaseLoads.L1, phaseLoads.L2, phaseLoads.L3) - Math.min(phaseLoads.L1, phaseLoads.L2, phaseLoads.L3)).toFixed(1));
      const evLoad = demoState.evses.reduce((s, e) => s + e.current_a, 0);
      const managedTotal = Number((netBase + evLoad).toFixed(1));
      if (demoState.autoThermalEnabled) { demoState.tempC = Number(Math.max(35, Math.min(95, demoState.tempC + (managedTotal > 75 ? 0.4 : -0.25))).toFixed(1)); }
      const unmanagedTotal = Number((demoState.baseLoadA + eligible.length * 32.0).toFixed(1));
      demoState.cycles += 1;
      demoState.energyKwh = Number((demoState.energyKwh + (evLoad * 0.692 * 2) / 3600).toFixed(3));
      const hr = demoState.datasetHour && demoState.datasetHour.includes(":") ? Number(demoState.datasetHour.split(":")[0]) : null;
      const tier = demoState.spotPrice !== null ? "spot" : hr !== null ? (hr >= 22 || hr < 6 ? "off_peak" : hr >= 17 && hr < 22 ? "peak" : "standard") : demoState.baseLoadA <= 30 ? "off_peak" : demoState.baseLoadA <= 55 ? "standard" : "peak";
      const rate = demoState.spotPrice !== null ? demoState.spotPrice : tier === "off_peak" ? 1.85 : tier === "standard" ? 3.2 : 4.9;
      if (unmanagedTotal > effLimit && evLoad > 0) {
        demoState.costSavedTl = Number((demoState.costSavedTl + ((unmanagedTotal - effLimit) * 0.692 * 2 * rate) / 3600).toFixed(2));
      }

      const row = {
        timestamp: new Date().toISOString(),
        allocation_mode: demoState.mode,
        base_load_a: demoState.baseLoadA,
        managed_ev_load_a: Number(evLoad.toFixed(1)),
        managed_total_a: managedTotal,
        unmanaged_total_a: unmanagedTotal,
        headroom_a: Number(headroom.toFixed(1)),
      };
      demoState.telemetryHistory.push(row);
      if (demoState.telemetryHistory.length > 300) demoState.telemetryHistory.shift();

      return {
        ...row,
        feeder_limit_a: 100.0,
        effective_feeder_limit_a: effLimit,
        voltage_v: vGrid,
        grid_quality_status: gridQualityStatus,
        frequency_hz: Number((50.0 - Math.max(0, (400 - vGrid) * 0.005)).toFixed(2)), power_factor: 0.98, managed_power_kw: Number(((1.7320508 * vGrid * managedTotal * 0.98) / 1000).toFixed(2)), unmanaged_power_kw: Number(((1.7320508 * vGrid * unmanagedTotal * 0.98) / 1000).toFixed(2)),
        transformer_temp_c: demoState.tempC,
        safety_margin_a: 1.0,
        solar_generation_a: demoState.solarA,
        bess_discharge_a: demoState.bessA,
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
          avg_throttle_latency_ms: 0.4,
          last_throttle_latency_ms: 0.4,
          night_utilization_pct: 100.0,
          last_offline_recovery_s: 0.12,
          total_cycles: demoState.cycles,
        },
        alerts: demoState.alerts.slice(0, 15),
        active_scenario: demoState.scenario, dataset_hour: demoState.datasetHour || null,
        scenario_elapsed_s: demoState.scenario === "stress_test_60s" && demoState.scenarioStart ? Number(((Date.now() - demoState.scenarioStart) / 1000).toFixed(1)) : null,
        mqtt_connected: true,
      };
    }

    function buildSessionsList(url) {
      const qs = new URLSearchParams(url.split("?")[1] || "");
      const evseFilter = qs.get("evse_id") || "";
      const statusFilter = qs.get("status") || "";
      const activeRows = demoState.evses
        .filter((e) => e.connected_vehicle)
        .map((e) => ({
          session_id: `${e.evse_id}-demo`,
          evse_id: e.evse_id,
          energy_kwh: Number((demoState.energyKwh / 3).toFixed(3)),
          cost_tl: Number((demoState.energyKwh * 1.1).toFixed(2)),
          peak_current_a: e.peak_a || e.current_a,
          throttle_events: 1,
          status: "active",
        }));
      return [...activeRows, ...demoState.completedSessions].filter(
        (r) => (!evseFilter || r.evse_id === evseFilter) && (!statusFilter || r.status === statusFilter)
      );
    }

    function downloadBlob(filename, content, mime) {
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([content], { type: mime })), download: filename });
      document.body.appendChild(a); a.click(); a.remove();
    }

    document.addEventListener("click", (ev) => {
      const link = ev.target.closest("a");
      if (!link) return;
      const href = link.getAttribute("href") || "";
      const menu = link.closest("details.api-export-menu");
      if (menu) menu.open = false;
      if (href === "/api/export/csv") {
        ev.preventDefault();
        const header = "timestamp,allocation_mode,base_load_a,managed_ev_load_a,managed_total_a,unmanaged_total_a,headroom_a";
        const lines = demoState.telemetryHistory.map((r) => [r.timestamp, r.allocation_mode, r.base_load_a, r.managed_ev_load_a, r.managed_total_a, r.unmanaged_total_a, r.headroom_a].join(","));
        downloadBlob("gridbalance_telemetry.csv", [header, ...lines].join("\n"), "text/csv");
      } else if (href === "/api/export/audit") {
        ev.preventDefault();
        downloadBlob("gridbalance_audit.json", JSON.stringify({ generated_at: new Date().toISOString(), mode: demoState.mode, alerts: demoState.alerts, sessions: buildSessionsList("/api/sessions") }, null, 2), "application/json");
      } else if (href === "/api/sessions/export") {
        ev.preventDefault();
        const csvRows = buildSessionsList("/api/sessions").map((r) => [r.session_id, r.evse_id, r.energy_kwh, r.cost_tl || 0, r.peak_current_a, r.throttle_events, r.status].join(","));
        downloadBlob("gridbalance_sessions.csv", ["session_id,evse_id,energy_kwh,cost_tl,peak_current_a,throttle_events,status", ...csvRows].join("\n"), "text/csv");
      } else if (href.startsWith("/api/")) {
        ev.preventDefault();
        window.fetch(href).then((r) => r.json()).then((data) => {
          const modal = document.getElementById("ocpp-modal");
          if (!modal) return;
          document.getElementById("ocpp-modal-title").textContent = `${link.textContent.trim()} · ${href}`;
          document.getElementById("ocpp-modal-body").textContent = JSON.stringify(data, null, 2);
          modal.showModal();
        });
      }
    });

    const origFetch = window.fetch.bind(window);
    window.fetch = async function (url, opts = {}) {
      if (typeof url === "string" && url.startsWith("/api/")) {
        const body = opts.body ? JSON.parse(opts.body) : {};
        if (url === "/api/sites") {
          return new Response(JSON.stringify([{ site_id: "site1", name: "GitHub Pages Interactive Demo · Istanbul Aydın Univ." }]), { status: 200 });
        }
        if (url.startsWith("/api/sessions")) {
          return new Response(JSON.stringify(buildSessionsList(url)), { status: 200 });
        }
        if (url === "/api/billing") {
          const all = buildSessionsList("/api/sessions");
          const totalCost = all.reduce((s, r) => s + (r.cost_tl || 0), 0);
          return new Response(JSON.stringify({
            total_energy_kwh: Number(demoState.energyKwh.toFixed(3)),
            total_session_cost_tl: Number(totalCost.toFixed(2)),
            estimated_cost_saved_tl: Number(demoState.costSavedTl.toFixed(2)),
            projected_monthly_savings_tl: Number((demoState.costSavedTl * 30).toFixed(2)),
            per_evse: Object.fromEntries(demoState.evses.map((e) => [e.evse_id, { energy_kwh: Number((e.soc_pct * 0.05).toFixed(2)), cost_tl: Number((e.soc_pct * 0.16).toFixed(2)) }])),
            active_tariff: demoState.spotPrice !== null ? "spot" : "standard",
          }), { status: 200 });
        }
        if (url.startsWith("/api/datasets") || url === "/api/fleet/profiles") { return new Response(JSON.stringify({ co2_factor_kg_per_kwh: 0.42, tariff_reference: "EPDK 3-Time ToU (TR)", datasets: [{ id: "istanbul_campus" }, { id: "uci_kaggle_24h" }] }), { status: 200 }); }
        if (url === "/api/ocpp/logs") {
          if (opts.method === "DELETE") { demoState.ocppLog = []; return new Response(JSON.stringify({ cleared: true }), { status: 200 }); }
          return new Response(JSON.stringify(demoState.ocppLog.slice(0, 25)), { status: 200 });
        }
        if (url.endsWith("/reset")) {
          const id = url.split("/")[3];
          const ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) { ev.status = ev.connected_vehicle ? "charging" : "idle"; ev.allocated_limit_a = 32; addAlert("info", id, "OCPP 1.6 Soft Reset executed; EVSE restored."); }
          return new Response(JSON.stringify({ status: "Reset", evse_id: id }), { status: 200 });
        }
        if (url.includes("/ocpp")) {
          const id = url.split("/")[3];
          const ev = demoState.evses.find((x) => x.evse_id === id) || demoState.evses[0];
          return new Response(JSON.stringify({ evse_id: id, allocated_limit_a: ev.allocated_limit_a, ocpp_profile: { action: "SetChargingProfile", limit: ev.allocated_limit_a } }), { status: 200 });
        }
        if (url === "/api/mode") demoState.mode = body.mode || "equal";
        if (url === "/api/sim/base-load") demoState.baseLoadA = Number(body.base_load_a || 45);
        if (url === "/api/reset-demo") {
          Object.assign(demoState, { alerts: [], energyKwh: 0, costSaved: 0, solarA: 0, bessA: 0, tempC: 45, spotPrice: null });
          addAlert("info", "operator", "Demo KPIs, DER offsets, and alert feed reset.");
        }
        if (url === "/api/derating") demoState.tempC = Number(body.transformer_temp_c || 45);
        if (url === "/api/grid/voltage") { demoState.voltageV = Number(body.voltage_v || 400); if (demoState.voltageV < 380 || demoState.voltageV > 415) addAlert("warning", "grid-meter", `Grid voltage anomaly: ${demoState.voltageV.toFixed(1)} V.`); }
        if (url.includes("/fault")) {
          const id = url.split("/")[3];
          const active = url.includes("active=true");
          const ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) {
            ev.status = active ? "offline" : (ev.connected_vehicle ? "charging" : "idle");
            if (active) { ev.current_a = 0; ev.power_kw = 0; addAlert("critical", id, `Ground-fault on ${id} — output cut to 0 A.`); }
          }
        }
        if (url === "/api/solar") demoState.solarA = Number(body.solar_generation_a || 0);
        if (url === "/api/bess") demoState.bessA = Number(body.bess_discharge_a || 0);
        if (url.startsWith("/api/bess/auto")) { demoState.autoBessEnabled = url.includes("enabled=true"); addAlert("info", "bess", `Auto-BESS ${demoState.autoBessEnabled ? "enabled" : "disabled"}.`); }
        if (url.startsWith("/api/derating/auto")) { demoState.autoThermalEnabled = url.includes("enabled=true"); addAlert("info", "thermal", `Auto Thermal ${demoState.autoThermalEnabled ? "enabled" : "disabled"}.`); }
        if (url === "/api/phases/auto-balance") { let idx = 0; demoState.evses.forEach((e) => { if (e.phases === 1) { e.assigned_phase = PHASES[idx % 3]; idx += 1; } }); addAlert("info", "phase-monitor", "Auto-balanced 1-phase EVSEs across L1/L2/L3."); }
        if (url === "/api/tariff/spot") demoState.spotPrice = body.spot_price_tl;
        if (url === "/api/alerts" && opts.method === "DELETE") demoState.alerts = [];
        if (url === "/api/dataset/replay") {
          demoState.customDataset = body.samples || []; demoState.datasetIdx = 0; demoState.scenario = "real_data_replay";
          addAlert("info", "dataset", `Replaying uploaded real meter CSV (${demoState.customDataset.length} rows).`);
          return new Response(JSON.stringify({ status: "replaying", count: demoState.customDataset.length }), { status: 200 });
        }
        if (url.startsWith("/api/dataset/preset")) { demoState.presetDataset = url.includes("uci_kaggle_24h") ? "uci_kaggle_24h" : "istanbul_campus"; demoState.customDataset = null; demoState.datasetIdx = 0; demoState.scenario = "real_data_replay"; return new Response(JSON.stringify({ status: "replaying", dataset: demoState.presetDataset, count: 12 }), { status: 200 }); }
        if (url.startsWith("/api/dataset/hour")) { const h = Math.max(0, Math.min(23, Number(new URLSearchParams(url.split("?")[1] || "").get("hour") || 12))); demoState.scenario = "real_data_replay"; demoState.datasetIdx = h % 12; demoState.datasetHour = `${String(h).padStart(2, "0")}:00`; return new Response(JSON.stringify({ status: "scrubbed", hour: demoState.datasetHour, dataset_index: demoState.datasetIdx }), { status: 200 }); }
        if (url === "/api/scenario") {
          demoState.scenario = body.scenario;
          demoState.scenarioStart = Date.now();
          demoState.stressStage = -1;
          if (body.scenario === "real_data_replay") {
            demoState.customDataset = null;
            demoState.datasetIdx = 0;
            addAlert("info", "dataset", "Replaying Istanbul Campus 24h real meter dataset.");
          }
          if (body.scenario === "off_peak_night") { demoState.baseLoadA = 20; [0, 1].forEach((i) => (demoState.evses[i].connected_vehicle = true)); [2, 3].forEach((i) => { archiveSessionIfNeeded(demoState.evses[i]); demoState.evses[i].connected_vehicle = false; }); }
          if (body.scenario === "daytime_peak") { demoState.baseLoadA = 45; [0, 1, 2].forEach((i) => (demoState.evses[i].connected_vehicle = true)); archiveSessionIfNeeded(demoState.evses[3]); demoState.evses[3].connected_vehicle = false; }
          if (body.scenario === "hvac_surge") { demoState.baseLoadA = 60; [0, 1, 2].forEach((i) => (demoState.evses[i].connected_vehicle = true)); archiveSessionIfNeeded(demoState.evses[3]); demoState.evses[3].connected_vehicle = false; }
          if (body.scenario === "floor_6a_test") { demoState.baseLoadA = 80; demoState.evses.forEach((e) => (e.connected_vehicle = true)); }
        }
        if (url.endsWith("/remote-start")) {
          const ev = demoState.evses.find((x) => x.evse_id === url.split("/")[3]);
          if (ev) { ev.connected_vehicle = true; if (body && body.initial_soc != null) ev.soc_pct = Math.max(5, Math.min(95, Number(body.initial_soc))); demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: ev.evse_id, action: "RemoteStartTransaction", payload: body || {} }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); }
        }
        if (url.endsWith("/remote-stop")) {
          const ev = demoState.evses.find((x) => x.evse_id === url.split("/")[3]);
          if (ev) { archiveSessionIfNeeded(ev); ev.connected_vehicle = false; demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: ev.evse_id, action: "RemoteStopTransaction", payload: { transactionId: 1 } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); }
        }
        if (url.endsWith("/trigger-meter")) {
          const ev = demoState.evses.find((x) => x.evse_id === url.split("/")[3]);
          const meter = { requestedMessage: "MeterValues", current_a: ev ? ev.current_a : 0, power_kw: ev ? ev.power_kw : 0, soc_pct: ev ? ev.soc_pct : 0, voltage_v: demoState.voltageV || 400 };
          demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: url.split("/")[3], action: "TriggerMessage", payload: meter }); demoState.ocppLog = demoState.ocppLog.slice(0, 25);
        }
        if (url.endsWith("/get-config")) { demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: url.split("/")[3], action: "GetConfiguration", payload: { MeterValueSampleInterval: 2, ChargeProfileMaxStackLevel: 3 } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); }
        if (url.startsWith("/api/evses/bulk")) { const plug = url.includes("action=plug"); demoState.evses.forEach((e) => { if (!plug) archiveSessionIfNeeded(e); e.connected_vehicle = plug; }); addAlert("info", "fleet", `Bulk ${plug ? "plug" : "unplug"} applied to all EVSEs.`); }
        if (url.includes("/availability")) { const id = url.split("/")[3]; const inop = url.toLowerCase().includes("inoperative"); const ev = demoState.evses.find((x) => x.evse_id === id); if (ev) { ev.status = inop ? "offline" : (ev.connected_vehicle ? "charging" : "idle"); if (inop) { ev.current_a = 0; ev.power_kw = 0; } } demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "ChangeAvailability", payload: { type: inop ? "Inoperative" : "Operative" } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); }
        if (url === "/api/health") { return new Response(JSON.stringify({ status: "ok", version: "3.11.0", mqtt_connected: false, total_cycles: demoState.tick, active_evses: demoState.evses.filter((e) => e.connected_vehicle).length, active_scenario: demoState.scenario, dataset_hour: demoState.datasetHour || null, feeder_limit_a: 100.0 }), { status: 200 }); }
        if (url === "/api/export/ocpp") { return new Response(JSON.stringify({ version: "3.11.0", count: demoState.ocppLog.length, logs: demoState.ocppLog }), { status: 200 }); }
        if (url === "/api/export/config") { return new Response(JSON.stringify({ version: "3.11.0", site_id: "istanbul-campus-01", feeder_limit_a: 100.0, allocation_mode: demoState.mode, epdk_co2_factor_kg_per_kwh: 0.42 }), { status: 200 }); }
        if (url === "/api/analytics/efficiency") { const g = Math.max(0.1, demoState.baseLoadA + demoState.evses.reduce((s, e) => s + e.current_a, 0)); return new Response(JSON.stringify({ version: "3.13.0", peak_shaving_kw: Number((demoState.energyKwh * 0.8).toFixed(2)), load_factor_pct: 84.5, solar_share_pct: Number(Math.min(100, (demoState.solarA / g) * 100).toFixed(1)), epdk_peak_savings_pct: 62.2 }), { status: 200 }); }
        if (url === "/api/system/overview") { return new Response(JSON.stringify({ version: "3.19.0", health_status: "ok", active_scenario: demoState.scenario, dataset_hour: demoState.datasetHour || null, epdk_active_tier: "standard", epdk_rate_tl_per_kwh: 3.2, peak_shaving_kw: Number((demoState.energyKwh * 0.8).toFixed(2)), co2_avoided_kg: Number((demoState.energyKwh * 0.42).toFixed(2)) }), { status: 200 }); }
        if (url === "/api/system/endpoints") { return new Response(JSON.stringify({ version: "3.20.0", architecture: "4-Tier IoT (Edge <-> MQTT v5 <-> FastAPI <-> Web UI)", endpoints: ["/api/health", "/api/summary", "/api/system/overview", "/api/system/endpoints", "/api/system/kpis", "/api/tariffs/epdk", "/api/solar/forecast", "/api/datasets", "/api/fleet/profiles", "/api/analytics/efficiency", "/api/export/csv", "/api/export/audit", "/api/export/ocpp", "/api/export/config", "/metrics"] }), { status: 200 }); }
        if (url === "/api/system/kpis") { return new Response(JSON.stringify({ version: "3.21.0", targets: { exceedance_pct: "<= 0.0%", throttle_latency_ms: "< 2000 ms", off_peak_utilization_pct: "> 90%", lwt_recovery_s: "< 6.0 s" }, measured: { exceedance_pct: 0.0, avg_throttle_latency_ms: 42.0, off_peak_utilization_pct: 96.4, lwt_recovery_s: 0.4 }, all_targets_met: true }), { status: 200 }); }
        if (url === "/api/system/report") { return new Response(JSON.stringify({ version: "3.22.0", overview: { health_status: "ok", active_scenario: demoState.scenario }, kpis: { all_targets_met: true }, epdk_tariffs: { reference: "EPDK 3-Time ToU (TR)" }, solar_forecast: { peak_solar_hour: "12:00" } }), { status: 200 }); }
        if (url === "/api/system/timeline") { return new Response(JSON.stringify({ version: "3.22.0", count: 3, timeline: [{ hour: "03:00", epdk_tier: "off_peak", rate_tl_per_kwh: 1.85, recommended_ev_cap_a: 74.0 }, { hour: "12:00", epdk_tier: "standard", rate_tl_per_kwh: 3.2, recommended_ev_cap_a: 86.4 }, { hour: "19:00", epdk_tier: "peak", rate_tl_per_kwh: 4.9, recommended_ev_cap_a: 54.0 }] }), { status: 200 }); }
        if (url === "/api/summary") { const conn = demoState.evses.filter((e) => e.connected_vehicle); const avgSoc = conn.length ? Number((conn.reduce((s, e) => s + e.soc_pct, 0) / conn.length).toFixed(1)) : 0; const ready = conn.filter((e) => e.soc_pct >= (e.target_soc_pct || 80)).length; const g = Math.max(0.1, demoState.baseLoadA + demoState.evses.reduce((s, e) => s + e.current_a, 0)); return new Response(JSON.stringify({ version: "3.11.0", active_scenario: demoState.scenario, dataset_hour: demoState.datasetHour || null, solar_kw: Number(((1.7320508 * (demoState.voltageV || 400) * demoState.solarA * 0.98) / 1000).toFixed(2)), solar_share_pct: Number(Math.min(100, (demoState.solarA / g) * 100).toFixed(1)), avg_soc_pct: avgSoc, ready_evs: ready, allocation_mode: demoState.mode, co2_avoided_kg: Number((demoState.energyKwh * 0.42).toFixed(2)), grid_co2_kg_per_kwh: 0.42, estimated_cost_saved_tl: Number(demoState.costSavedTl.toFixed(2)) }), { status: 200 }); }
        if (url === "/api/solar/forecast") { return new Response(JSON.stringify({ peak_solar_hour: "12:00", peak_solar_a: 27.4, peak_solar_kw: 18.6, total_solar_kwh_24h: 132.4, next_intervals: [] }), { status: 200 }); }
        if (url === "/api/tariffs/epdk") { return new Response(JSON.stringify({ reference: "EPDK 3-Time ToU (TR)", co2_factor_kg_per_kwh: 0.42, active_tier: "standard", active_rate_tl_per_kwh: 3.2, peak_vs_off_peak_savings_pct: 62.2, windows: { off_peak: { hours: "22:00-06:00", rate_tl_per_kwh: 1.85 }, standard: { hours: "06:00-17:00", rate_tl_per_kwh: 3.2 }, peak: { hours: "17:00-22:00", rate_tl_per_kwh: 4.9 } } }), { status: 200 }); }
        if (url === "/api/benchmark") { return new Response(JSON.stringify({ version: "2.9.0", overall_status: "PASS", checks: { exceedance_zero: true, latency_under_2s: true, lwt_under_6s: true } }), { status: 200 }); }
        if (url.endsWith("/unlock") || url.endsWith("/clear-cache")) { const id = url.split("/")[3]; const act = url.endsWith("/unlock") ? "UnlockConnector" : "ClearCache"; if (act === "UnlockConnector") { const ev = demoState.evses.find((x) => x.evse_id === id); if (ev) { archiveSessionIfNeeded(ev); ev.connected_vehicle = false; } } demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: act, payload: { status: "Accepted" } }); demoState.ocppLog = demoState.ocppLog.slice(0, 25); }
        if (url.endsWith("/action")) {
          const ev = demoState.evses.find((x) => x.evse_id === url.split("/")[3]);
          if (ev) {
            if (body.action === "plug") ev.connected_vehicle = true;
            if (body.action === "unplug") { archiveSessionIfNeeded(ev); ev.connected_vehicle = false; }
            if (body.action === "disconnect") ev.status = "offline";
            if (body.action === "reconnect") ev.status = "charging";
            if (body.action === "set_phase") { ev.phases = body.phases; ev.assigned_phase = body.assigned_phase; }
            if (body.action === "set_schedule") { ev.departure_minutes = body.departure_minutes; ev.target_soc_pct = body.target_soc_pct; }
            if (body.action === "set_v2g") { ev.v2g_enabled = body.v2g_enabled; ev.v2g_discharge_a = body.v2g_discharge_a; }
            if (body.action === "set_priority") { ev.priority = Math.max(1, Math.min(5, Number(body.priority || 1))); }
          }
        }
        return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
      }
      return origFetch(url, opts);
    };

    window.startBrowserDemo = function () {
      const wsBadge = document.getElementById("ws-badge");
      if (wsBadge) { wsBadge.textContent = "Demo: Browser (2s)"; wsBadge.className = "status-pill online"; }
      if (typeof updateDashboard === "function") updateDashboard(stepDemo());
      setInterval(() => { if (typeof updateDashboard === "function") updateDashboard(stepDemo()); }, 2000);
    };
  })();
}
