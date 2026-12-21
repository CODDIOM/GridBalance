/**
 * Initial state factory, scenario timeline progression, and pure physics helpers
 * for the browser-side static GitHub Pages simulator.
 */
(function () {
  const PHASES = ["L1", "L2", "L3"];

  function createDemoState() {
    return {
      mode: "soc_priority",
      activeSiteId: "site1",
      feederLimitA: 100.0,
      safetyMarginA: 1.0,
      tariffRates: { off_peak: 1.85, standard: 3.2, peak: 4.9 },
      baseLoadA: 45.0,
      solarA: 0.0,
      bessA: 0.0,
      tempC: 45.0,
      voltageV: 400.0,
      spotPrice: null,
      scenario: "daytime_peak",
      scenarioStart: null,
      stressStage: -1,
      energyKwh: 0.0,
      costSavedTl: 0.0,
      cycles: 0,
      autoBessEnabled: true,
      autoThermalEnabled: true,
      agentMode: "auto",
      agentCapA: null,
      agentInsights: [],
      agentNarrative: "",
      agentLog: [],
      agentOutcomes: [],
      tariffTier: "standard",
      tariffRate: 3.2,
      bessSoc: 80.0,
      ocppLog: [
        { timestamp: new Date().toISOString(), evse_id: "evse-1", action: "SetChargingProfile", payload: { stackLevel: 1, chargingSchedule: { chargingRateUnit: "A", limit: 21.0 } } },
        { timestamp: new Date().toISOString(), evse_id: "evse-2", action: "BootNotification", payload: { protocol: "OCPP 2.0.1", reason: "PowerUp", status: "Accepted" } },
        { timestamp: new Date().toISOString(), evse_id: "evse-3", action: "StatusNotification", payload: { connectorStatus: "Occupied", phases: 3 } },
        { timestamp: new Date().toISOString(), evse_id: "evse-1", action: "MeterValues", payload: { voltage_v: 400.0, current_a: 21.0, soc_pct: 32.0 } },
        { timestamp: new Date().toISOString(), evse_id: "evse-4", action: "SecurityEventNotification", payload: { type: "TLS13SessionEstablished", techInfo: "MQTT v5 ACL verified" } },
      ],
      telemetryHistory: [],
      completedSessions: [
        { session_id: "evse-1-08a2", evse_id: "evse-1", energy_kwh: 18.42, cost_tl: 34.08, peak_current_a: 31.8, throttle_events: 2, status: "completed" },
        { session_id: "evse-2-19f4", evse_id: "evse-2", energy_kwh: 14.15, cost_tl: 45.28, peak_current_a: 24.5, throttle_events: 1, status: "completed" },
        { session_id: "evse-4-32c1", evse_id: "evse-4", energy_kwh: 9.86, cost_tl: 31.55, peak_current_a: 19.2, throttle_events: 3, status: "completed" },
      ],
      alerts: [
        { id: "demo-1", severity: "info", source: "autopilot", message: "Autopilot active: 2s closed-loop SoC-Priority, Auto-BESS & Thermal Guard.", timestamp: new Date().toISOString() },
        { id: "demo-2", severity: "warning", source: "load-balancer", message: "Peak shaving clamped unmanaged 141.0 A wave to <= 99 A feeder limit.", timestamp: new Date().toISOString() },
        { id: "demo-3", severity: "info", source: "mqtt-v5", message: "TLS 1.3 & Mosquitto ACL topic isolation verified across 4 EVSEs.", timestamp: new Date().toISOString() },
        { id: "demo-4", severity: "info", source: "audit-sha256", message: "Tamper-evident SHA-256 ledger chain initialized (0 anomalies).", timestamp: new Date().toISOString() },
      ],
      evses: [
        { evse_id: "evse-1", status: "charging", current_a: 18.0, peak_a: 18.0, power_kw: 12.5, soc_pct: 32.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-2", status: "charging", current_a: 18.0, peak_a: 18.0, power_kw: 12.5, soc_pct: 46.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-3", status: "charging", current_a: 18.0, peak_a: 18.0, power_kw: 12.5, soc_pct: 61.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 18.0, connected_vehicle: true },
        { evse_id: "evse-4", status: "idle", current_a: 0.0, peak_a: 0.0, power_kw: 0.0, soc_pct: 50.0, target_soc_pct: 80.0, departure_minutes: 120, priority: 1, phases: 3, assigned_phase: "L1", v2g_enabled: false, v2g_discharge_a: 0.0, allocated_limit_a: 32.0, connected_vehicle: false },
      ],
    };
  }


  const DEMO_SITES = {
    site1: { name: "GitHub Pages Interactive Demo · Istanbul Aydın Univ.", feeder_limit_a: 100.0, safety_margin_a: 1.0 },
    site2: { name: "Engineering Block B Substation", feeder_limit_a: 160.0, safety_margin_a: 2.0 },
  };

  function demoSafetyMargin(demoState) {
    const raw = demoState && demoState.safetyMarginA != null ? Number(demoState.safetyMarginA) : 1.0;
    return Number.isFinite(raw) ? Math.max(0.0, raw) : 1.0;
  }

  function demoNaturalLimit(demoState) {
    const limit = Number((demoState && demoState.feederLimitA) || 100.0);
    const temp = Number((demoState && demoState.tempC) || 45.0);
    const volt = Number((demoState && demoState.voltageV) || 400.0);
    const floor = Math.min(60.0, limit);
    let out = limit;
    if (temp > 65.0) out = Math.max(floor, out - (temp - 65.0));
    if (volt < 380.0) out = Math.max(floor, out * Math.max(0.75, volt / 400.0));
    return Number(out.toFixed(1));
  }

  function demoSitesList(demoState) {
    const activeId = (demoState && demoState.activeSiteId) || "site1";
    return Object.keys(DEMO_SITES).map((id) => {
      const row = DEMO_SITES[id];
      const active = id === activeId;
      const limit = active ? Number(demoState.feederLimitA || row.feeder_limit_a) : row.feeder_limit_a;
      const margin = active ? demoSafetyMargin(demoState) : row.safety_margin_a;
      return {
        site_id: id,
        name: row.name,
        feeder_limit_a: limit,
        effective_feeder_limit_a: limit,
        safety_margin_a: margin,
        active,
        status: active ? "online" : "registered",
      };
    });
  }

  function activateDemoSite(demoState, siteId, addAlert) {
    const id = siteId === "site2" ? "site2" : "site1";
    const site = DEMO_SITES[id];
    demoState.activeSiteId = id;
    demoState.feederLimitA = site.feeder_limit_a;
    demoState.safetyMarginA = site.safety_margin_a;
    if (demoState.agentCapA != null) {
      const ceiling = Math.min(99, site.feeder_limit_a);
      demoState.agentCapA = Math.max(6, Math.min(ceiling, Number(demoState.agentCapA)));
    }
    if (typeof addAlert === "function") {
      addAlert("info", "sites", `Switched active substation to ${id} (${site.feeder_limit_a}A feeder cap, ${site.safety_margin_a}A margin).`);
    }
    return site;
  }

  function demoConfig(demoState, version) {
    const activeId = (demoState && demoState.activeSiteId) || "site1";
    const payload = {
      site_id: activeId,
      feeder_limit_a: Number((demoState && demoState.feederLimitA) || 100.0),
      safety_margin_a: demoSafetyMargin(demoState),
      allocation_mode: (demoState && demoState.mode) || "soc_priority",
      tariff_rates: (demoState && demoState.tariffRates) || { off_peak: 1.85, standard: 3.2, peak: 4.9 },
      sim_speed_multiplier: Number((demoState && demoState.simSpeedMultiplier) || 1.0),
      sim_paused: Boolean(demoState && demoState.simPaused),
    };
    return version ? { ...payload, version, epdk_co2_factor_kg_per_kwh: 0.42 } : payload;
  }

  function applyDemoOcppSetVariables(demoState, url, addAlert) {
    const id = url.split("/")[3];
    const qs = new URLSearchParams(url.split("?")[1] || "");
    const variable = qs.get("variable") || "MaxCurrentA";
    const value = qs.get("value") || "16.0";
    const ev = demoState.evses.find((x) => x.evse_id === id);
    if (variable === "MaxCurrentA") {
      const limitA = Number(value);
      if (!Number.isFinite(limitA)) {
        return { status: 400, body: { detail: "Invalid numeric value for MaxCurrentA" } };
      }
      if (limitA < 6.0 || limitA > 32.0) {
        return { status: 400, body: { detail: "MaxCurrentA must stay within IEC 61851-1 bounds (6.0-32.0 A)" } };
      }
      if (ev) ev.allocated_limit_a = limitA;
    }
    const p = {
      setVariableResult: [{ attributeStatus: "Accepted", component: "SmartChargingCtrlr", variable, attributeValue: value }],
    };
    demoState.ocppLog.unshift({ timestamp: new Date().toISOString(), evse_id: id, action: "SetVariables", payload: p });
    demoState.ocppLog = demoState.ocppLog.slice(0, 25);
    if (typeof addAlert === "function") addAlert("info", id, "OCPP 2.0.1 SetVariables applied.");
    return { status: 200, body: { status: "Accepted", evse_id: id, protocol: "ocpp2.0.1", payload: p } };
  }

  function evsePhases(e) {
    return e.phases === 3 ? PHASES : [e.assigned_phase || "L1"];
  }

  function computePowerKw(e, amps) {
    if (e.phases === 1) return Number((((400.0 / 1.7320508) * amps) / 1000.0).toFixed(2));
    return Number(((1.7320508 * 400.0 * amps) / 1000.0).toFixed(2));
  }

  function addDemoAlert(demoState, severity, source, message) {
    demoState.alerts.unshift({
      id: Math.random().toString(36).slice(2, 8),
      severity,
      source,
      message,
      timestamp: new Date().toISOString(),
    });
    demoState.alerts = demoState.alerts.slice(0, 30);
  }

  function archiveDemoSession(demoState, e) {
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

  function advanceDemoScenario(demoState) {
    if (demoState.scenario === "stress_test_60s" && demoState.scenarioStart !== null) {
      const elapsed = (Date.now() - demoState.scenarioStart) / 1000;
      if (elapsed < 10 && demoState.stressStage !== 0) {
        demoState.stressStage = 0;
        demoState.baseLoadA = 45;
        demoState.evses.forEach((e) => { archiveDemoSession(demoState, e); e.connected_vehicle = false; });
        addDemoAlert(demoState, "info", "stress-test", "Stage 1 (0–10s): Building idle at 45 A base load.");
      } else if (elapsed >= 10 && elapsed < 30 && demoState.stressStage !== 1) {
        demoState.stressStage = 1;
        demoState.baseLoadA = 45;
        [0, 1, 2].forEach((i) => (demoState.evses[i].connected_vehicle = true));
        addDemoAlert(demoState, "warning", "stress-test", "Stage 2 (10–30s): 3 EVs plugged in (Unmanaged = 141 A Trip!).");
      } else if (elapsed >= 30 && elapsed < 45 && demoState.stressStage !== 2) {
        demoState.stressStage = 2;
        demoState.baseLoadA = 60;
        addDemoAlert(demoState, "critical", "stress-test", "Stage 3 (30–45s): HVAC Surge (60 A base; Unmanaged = 156 A Fault!).");
      } else if (elapsed >= 45 && elapsed < 60 && demoState.stressStage !== 3) {
        demoState.stressStage = 3;
        archiveDemoSession(demoState, demoState.evses[2]);
        demoState.evses[2].connected_vehicle = false;
        addDemoAlert(demoState, "info", "stress-test", "Stage 4 (45–60s): EVSE-3 unplugged; headroom redistributed.");
      } else if (elapsed >= 60 && demoState.stressStage !== 4) {
        demoState.stressStage = 4;
        addDemoAlert(demoState, "info", "stress-test", "60-Second Stress Test completed with 0 breaker trips!");
      }
    }

    if (demoState.scenario === "daily_24h_cycle" && demoState.scenarioStart) {
      const elapsed = (Date.now() - demoState.scenarioStart) / 1000;
      if (elapsed < 16 && demoState.stressStage !== 10) {
        demoState.stressStage = 10; demoState.solarA = 0; demoState.baseLoadA = 20;
        [0, 1].forEach((i) => (demoState.evses[i].connected_vehicle = true));
        demoState.evses[2].connected_vehicle = false;
        addDemoAlert(demoState, "info", "daily-cycle", "00:00–08:00 Night Off-Peak: 20 A base, 0 A Solar.");
      } else if (elapsed >= 16 && elapsed < 32 && demoState.stressStage !== 11) {
        demoState.stressStage = 11; demoState.solarA = 25; demoState.baseLoadA = 45;
        demoState.evses[2].connected_vehicle = true;
        addDemoAlert(demoState, "info", "daily-cycle", "08:00–16:00 Midday Solar: 45 A base, 25 A Solar PV.");
      } else if (elapsed >= 32 && elapsed < 48 && demoState.stressStage !== 12) {
        demoState.stressStage = 12; demoState.solarA = 0; demoState.baseLoadA = 60;
        addDemoAlert(demoState, "warning", "daily-cycle", "16:00–24:00 Evening Peak: 60 A base, 0 A Solar.");
      } else if (elapsed >= 48 && demoState.stressStage !== 13) {
        demoState.stressStage = 13;
        addDemoAlert(demoState, "info", "daily-cycle", "24-Hour Daily Cycle completed!");
      }
    }
  }

  function buildDemoSessionsList(demoState, url) {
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

  function downloadDemoBlob(filename, content, mime) {
    const a = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(new Blob([content], { type: mime })),
      download: filename,
    });
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function handleDemoExportClick(ev, demoState, buildSessionsList, downloadBlob) {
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
        const demoTitle = document.getElementById("ocpp-modal-title");
        const demoBody = document.getElementById("ocpp-modal-body");
        if (demoTitle) demoTitle.textContent = `${link.textContent.trim()} · ${href}`;
        if (demoBody) demoBody.textContent = JSON.stringify(data, null, 2);
        modal.showModal();
      });
    }
  }

  function demoClampNumber(value, low, high, fallback, digits) {
    if (value === null || value === undefined || value === "") return fallback;
    const raw = Number(value);
    if (!Number.isFinite(raw)) return fallback;
    const clamped = Math.max(low, Math.min(high, raw));
    if (digits == null) return clamped;
    const factor = Math.pow(10, digits);
    return Math.round(clamped * factor) / factor;
  }

  function demoAllocWeight(e, mode) {
    if (mode === "equal") return 1.0;
    const soc = Number(e.soc_pct || 0);
    const target = e.target_soc_pct != null ? Number(e.target_soc_pct) : 80.0;
    const departure = e.departure_minutes != null ? Number(e.departure_minutes) : 120;
    const neededSoc = Math.max(5.0, target - soc);
    const urgency = (neededSoc / Math.max(15, departure)) * 60.0;
    return Math.max(1.0, (105.0 - soc) * Number(e.priority || 1) * (1.0 + urgency * 0.25));
  }

  function applyDemoTariffUpdate(rates, update) {
    const next = { ...(rates || {}) };
    ["off_peak", "standard", "peak"].forEach((k) => {
      if (update && update[k] != null && Number.isFinite(Number(update[k]))) next[k] = Math.max(0.1, Number(update[k]));
    });
    return next;
  }

  function applyDemoEvseCap(demoState, url, addAlert) {
    const id = url.split("/")[3];
    const ev = demoState.evses.find((x) => x.evse_id === id);
    if (!ev) return { status: 404, body: { detail: `Unknown EVSE ${id}` } };
    const qs = new URLSearchParams(url.split("?")[1] || "");
    if (!qs.has("cap_a")) {
      ev.manual_cap_a = null;
      if (typeof addAlert === "function") addAlert("info", id, `Per-EVSE manual cap cleared on ${id}.`);
      return { status: 200, body: { evse_id: id, manual_cap_a: null } };
    }
    const raw = qs.get("cap_a");
    if (raw == null || raw.trim() === "" || !Number.isFinite(Number(raw))) {
      return { status: 400, body: { detail: "cap_a must be a number" } };
    }
    const pinned = demoClampNumber(raw, 6.0, 32.0, 6.0, 1);
    ev.manual_cap_a = pinned;
    if (typeof addAlert === "function") addAlert("info", id, `Per-EVSE manual cap pinned to ${pinned.toFixed(1)} A on ${id}.`);
    return { status: 200, body: { evse_id: id, manual_cap_a: pinned } };
  }

  function applyDemoEvseAction(ev, body, archive) {
    const action = body.action;
    if (body.soc_pct != null && action !== "plug") ev.soc_pct = demoClampNumber(body.soc_pct, 0.0, 100.0, ev.soc_pct, 1);
    if (body.target_soc_pct != null) ev.target_soc_pct = demoClampNumber(body.target_soc_pct, 10.0, 100.0, ev.target_soc_pct, 1);
    if (body.departure_minutes != null) ev.departure_minutes = Math.trunc(demoClampNumber(body.departure_minutes, 5, 1440, ev.departure_minutes));
    if (body.priority != null) ev.priority = Math.trunc(demoClampNumber(body.priority, 1, 5, ev.priority));
    if (body.phases != null) ev.phases = Number(body.phases) === 1 ? 1 : 3;
    if (["L1", "L2", "L3"].includes(body.assigned_phase)) ev.assigned_phase = body.assigned_phase;
    if (action === "plug") {
      ev.connected_vehicle = true;
      if (body.soc_pct != null) ev.soc_pct = demoClampNumber(body.soc_pct, 5.0, 95.0, ev.soc_pct, 1);
      if (ev.status === "idle") ev.status = "charging";
    } else if (action === "unplug") {
      if (typeof archive === "function") archive(ev);
      ev.connected_vehicle = false;
      if (["charging", "paused_by_lb", "full"].includes(ev.status)) ev.status = "idle";
      ev.current_a = 0;
      ev.power_kw = 0;
    } else if (action === "disconnect") {
      ev.status = "offline";
      ev.current_a = 0;
      ev.power_kw = 0;
    } else if (action === "reconnect") {
      ev.status = ev.connected_vehicle ? "charging" : "idle";
    } else if (action === "set_v2g") {
      const enabled = Boolean(body.v2g_enabled);
      const raw = body.v2g_discharge_a != null ? Number(body.v2g_discharge_a) : (enabled ? (ev.v2g_discharge_a > 0 ? ev.v2g_discharge_a : 10.0) : 0.0);
      ev.v2g_enabled = enabled;
      ev.v2g_discharge_a = enabled ? demoClampNumber(raw, 0.0, 16.0, 10.0, 1) : 0.0;
    } else if (action === "fault") {
      ev.status = "offline";
      ev.current_a = 0;
      ev.power_kw = 0;
    } else if (action === "clear_fault") {
      ev.status = ev.connected_vehicle ? "charging" : "idle";
    }
  }

  window.GridBalanceDemoHelpers = {
    PHASES,
    createDemoState,
    demoSafetyMargin,
    demoNaturalLimit,
    demoSitesList,
    activateDemoSite,
    demoConfig,
    applyDemoOcppSetVariables,
    demoClampNumber,
    demoAllocWeight,
    applyDemoTariffUpdate,
    applyDemoEvseCap,
    applyDemoEvseAction,
    evsePhases,
    computePowerKw,
    addDemoAlert,
    archiveDemoSession,
    advanceDemoScenario,
    buildDemoSessionsList,
    downloadDemoBlob,
    handleDemoExportClick,
  };
})();
