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
      alerts: [
        {
          id: "demo-1",
          severity: "info",
          source: "pages-sim",
          message: "Interactive GitHub Pages Demo active (2s browser closed-loop).",
          timestamp: new Date().toISOString(),
        },
      ],
      evses: [
        { evse_id: "evse-1", status: "charging", current_a: 18.0, power_kw: 12.5, soc_pct: 32.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-2", status: "charging", current_a: 18.0, power_kw: 12.5, soc_pct: 46.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-3", status: "charging", current_a: 18.0, power_kw: 12.5, soc_pct: 61.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-4", status: "idle", current_a: 0.0, power_kw: 0.0, soc_pct: 50.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 32.0, connected_vehicle: false },
      ],
    };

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

    function stepDemo() {
      if (demoState.scenario === "stress_test_60s" && demoState.scenarioStart !== null) {
        const elapsed = (Date.now() - demoState.scenarioStart) / 1000;
        if (elapsed < 10 && demoState.stressStage !== 0) {
          demoState.stressStage = 0;
          demoState.baseLoadA = 45;
          demoState.evses.forEach((e) => (e.connected_vehicle = false));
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
          demoState.evses[2].connected_vehicle = false;
          addAlert("info", "stress-test", "Stage 4 (45–60s): EVSE-3 unplugged; headroom redistributed.");
        } else if (elapsed >= 60 && demoState.stressStage !== 4) {
          demoState.stressStage = 4;
          addAlert("info", "stress-test", "60-Second Stress Test completed with 0 breaker trips!");
        }
      }

      const effLimit = demoState.tempC <= 65 ? 100.0 : Math.max(60.0, 100.0 - (demoState.tempC - 65.0));
      const v2gTotal = demoState.evses.reduce((s, e) => s + (e.connected_vehicle && e.v2g_enabled && e.soc_pct > 25 ? e.v2g_discharge_a : 0), 0);
      const netBase = Math.max(0, demoState.baseLoadA - demoState.solarA - demoState.bessA - v2gTotal);
      const headroom = Math.max(0, effLimit - netBase - 1.0);

      const eligible = demoState.evses.filter((e) => e.connected_vehicle && e.status !== "offline" && !(e.v2g_enabled && e.v2g_discharge_a > 0));
      const active = [...eligible];
      while (active.length > 0 && headroom / active.length < 6.0) {
        active.sort((a, b) => b.soc_pct - a.soc_pct);
        const paused = active.shift();
        paused.allocated_limit_a = 0;
        paused.current_a = 0;
        paused.status = "paused_by_lb";
      }

      const share = active.length > 0 ? Math.min(32.0, Math.floor((headroom / active.length) * 10) / 10) : 0;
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
          e.status = "charging";
          e.allocated_limit_a = share;
          e.current_a = share;
          e.power_kw = Number(((1.73205 * 400 * share) / 1000).toFixed(2));
          e.soc_pct = Math.min(100, Number((e.soc_pct + 0.05).toFixed(1)));
        }
      });

      const evLoad = demoState.evses.reduce((s, e) => s + e.current_a, 0);
      const managedTotal = Number((netBase + evLoad).toFixed(1));
      const unmanagedTotal = Number((demoState.baseLoadA + eligible.length * 32.0).toFixed(1));
      demoState.cycles += 1;
      demoState.energyKwh = Number((demoState.energyKwh + (evLoad * 0.692 * 2) / 3600).toFixed(3));
      const tier = demoState.spotPrice !== null ? "spot" : demoState.baseLoadA <= 30 ? "off_peak" : demoState.baseLoadA <= 55 ? "standard" : "peak";
      const rate = demoState.spotPrice !== null ? demoState.spotPrice : tier === "off_peak" ? 1.85 : tier === "standard" ? 3.2 : 4.9;
      if (unmanagedTotal > effLimit && evLoad > 0) {
        demoState.costSavedTl = Number((demoState.costSavedTl + ((unmanagedTotal - effLimit) * 0.692 * 2 * rate) / 3600).toFixed(2));
      }

      return {
        timestamp: new Date().toISOString(),
        allocation_mode: demoState.mode,
        feeder_limit_a: 100.0,
        effective_feeder_limit_a: effLimit,
        transformer_temp_c: demoState.tempC,
        safety_margin_a: 1.0,
        base_load_a: demoState.baseLoadA,
        solar_generation_a: demoState.solarA,
        bess_discharge_a: demoState.bessA,
        v2g_total_a: v2gTotal,
        net_base_load_a: netBase,
        managed_ev_load_a: Number(evLoad.toFixed(1)),
        managed_total_a: managedTotal,
        unmanaged_total_a: unmanagedTotal,
        headroom_a: Number(headroom.toFixed(1)),
        phase_loads_a: { L1: managedTotal, L2: managedTotal, L3: managedTotal },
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
          last_throttle_latency_ms: 0.4,
          night_utilization_pct: 100.0,
          last_offline_recovery_s: 0.12,
          total_cycles: demoState.cycles,
        },
        alerts: demoState.alerts.slice(0, 15),
        active_scenario: demoState.scenario,
        scenario_elapsed_s: demoState.scenario === "stress_test_60s" && demoState.scenarioStart ? Number(((Date.now() - demoState.scenarioStart) / 1000).toFixed(1)) : null,
        mqtt_connected: true,
      };
    }

    const origFetch = window.fetch.bind(window);
    window.fetch = async function (url, opts = {}) {
      if (typeof url === "string" && url.startsWith("/api/")) {
        const body = opts.body ? JSON.parse(opts.body) : {};
        if (url === "/api/sites") {
          return new Response(JSON.stringify([{ site_id: "site1", name: "GitHub Pages Interactive Demo · Istanbul Aydın Univ." }]), { status: 200 });
        }
        if (url.startsWith("/api/sessions")) {
          const rows = demoState.evses.filter((e) => e.connected_vehicle).map((e) => ({
            session_id: `${e.evse_id}-demo`,
            evse_id: e.evse_id,
            energy_kwh: Number((demoState.energyKwh / 3).toFixed(3)),
            cost_tl: Number((demoState.energyKwh * 1.1).toFixed(2)),
            peak_current_a: e.current_a,
            throttle_events: 1,
            status: "active",
          }));
          return new Response(JSON.stringify(rows), { status: 200 });
        }
        if (url.includes("/ocpp")) {
          const id = url.split("/")[3];
          const ev = demoState.evses.find((x) => x.evse_id === id) || demoState.evses[0];
          return new Response(JSON.stringify({ evse_id: id, allocated_limit_a: ev.allocated_limit_a, ocpp_profile: { action: "SetChargingProfile", limit: ev.allocated_limit_a } }), { status: 200 });
        }
        if (url === "/api/mode") demoState.mode = body.mode || "equal";
        if (url === "/api/derating") demoState.tempC = Number(body.transformer_temp_c || 45);
        if (url === "/api/solar") demoState.solarA = Number(body.solar_generation_a || 0);
        if (url === "/api/bess") demoState.bessA = Number(body.bess_discharge_a || 0);
        if (url === "/api/tariff/spot") demoState.spotPrice = body.spot_price_tl;
        if (url === "/api/alerts" && opts.method === "DELETE") demoState.alerts = [];
        if (url === "/api/scenario") {
          demoState.scenario = body.scenario;
          demoState.scenarioStart = Date.now();
          demoState.stressStage = -1;
          if (body.scenario === "off_peak_night") { demoState.baseLoadA = 20; [0, 1].forEach((i) => (demoState.evses[i].connected_vehicle = true)); [2, 3].forEach((i) => (demoState.evses[i].connected_vehicle = false)); }
          if (body.scenario === "daytime_peak") { demoState.baseLoadA = 45; [0, 1, 2].forEach((i) => (demoState.evses[i].connected_vehicle = true)); demoState.evses[3].connected_vehicle = false; }
          if (body.scenario === "hvac_surge") { demoState.baseLoadA = 60; [0, 1, 2].forEach((i) => (demoState.evses[i].connected_vehicle = true)); demoState.evses[3].connected_vehicle = false; }
          if (body.scenario === "floor_6a_test") { demoState.baseLoadA = 80; demoState.evses.forEach((e) => (e.connected_vehicle = true)); }
        }
        if (url.endsWith("/remote-start")) {
          const id = url.split("/")[3];
          const ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) ev.connected_vehicle = true;
        }
        if (url.endsWith("/remote-stop")) {
          const id = url.split("/")[3];
          const ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) ev.connected_vehicle = false;
        }
        if (url.endsWith("/action")) {
          const id = url.split("/")[3];
          const ev = demoState.evses.find((x) => x.evse_id === id);
          if (ev) {
            if (body.action === "plug") ev.connected_vehicle = true;
            if (body.action === "unplug") ev.connected_vehicle = false;
            if (body.action === "disconnect") ev.status = "offline";
            if (body.action === "reconnect") ev.status = "charging";
            if (body.action === "set_phase") { ev.phases = body.phases; ev.assigned_phase = body.assigned_phase; }
            if (body.action === "set_schedule") { ev.departure_minutes = body.departure_minutes; ev.target_soc_pct = body.target_soc_pct; }
            if (body.action === "set_v2g") { ev.v2g_enabled = body.v2g_enabled; ev.v2g_discharge_a = body.v2g_discharge_a; }
          }
        }
        return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
      }
      return origFetch(url, opts);
    };

    window.startBrowserDemo = function () {
      const wsBadge = document.getElementById("ws-badge");
      if (wsBadge) {
        wsBadge.textContent = "Demo: Browser (2s)";
        wsBadge.className = "status-pill online";
      }
      if (typeof updateDashboard === "function") updateDashboard(stepDemo());
      setInterval(() => {
        if (typeof updateDashboard === "function") updateDashboard(stepDemo());
      }, 2000);
    };
  })();
}
