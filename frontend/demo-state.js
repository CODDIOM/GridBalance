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
      peakShavedA: 0.0,
      nightUtilizationPct: 0.0,
      cycles: 0,
      autoBessEnabled: true,
      autoThermalEnabled: true,
      agentMode: "auto",
      agentCapA: null,
      aiPlanApplied: false,
      agentInsights: [],
      agentNarrative: "",
      agentLog: [],
      agentOutcomes: [],
      tariffTier: "standard",
      tariffRate: 3.2,
      bessSoc: 80.0,
      ocppLog: [
        { timestamp: new Date().toISOString(), evse_id: "evse-1", action: "SetChargingProfile", payload: { connectorId: 1, csChargingProfiles: { stackLevel: 1, chargingSchedule: { chargingRateUnit: "A", chargingSchedulePeriod: [{ startPeriod: 0, limit: 21.0, numberPhases: 3 }] } } } },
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
    const activeId = (demoState && demoState.activeSiteId) || "site1", snap = (demoState && demoState.lastSnapshot) || {}, activeEvses = ((demoState && demoState.evses) || []).filter((e) => e.connected_vehicle).length;
    return Object.keys(DEMO_SITES).map((id) => {
      const row = DEMO_SITES[id], active = id === activeId, limit = active ? Number(demoState.feederLimitA || row.feeder_limit_a) : row.feeder_limit_a, margin = active ? demoSafetyMargin(demoState) : row.safety_margin_a;
      return { site_id: id, name: row.name, feeder_limit_a: limit, effective_feeder_limit_a: active ? demoNaturalLimit(demoState) : limit, safety_margin_a: margin, managed_total_a: active ? Number(snap.managed_total_a || 0) : 0.0, active_evses: active ? activeEvses : 0, v2g_total_a: active ? Number(snap.v2g_total_a || 0) : 0.0, active, status: active ? (snap.mqtt_connected ? "online" : "standby") : "registered" };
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
    const id = decodeURIComponent(url.split("/")[3] || "");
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
    if (typeof addAlert === "function") addAlert("info", id, `OCPP 2.0.1 SetVariables (${variable}=${value}) applied.`);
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
      operator: "system",
    });
    demoState.alerts = demoState.alerts.slice(0, 100);
  }

  function archiveDemoSession(demoState, e) {
    if (e.peak_a > 0) {
      demoState.completedSessions.unshift({
        session_id: `${e.evse_id}-${Math.random().toString(36).slice(2, 6)}`,
        evse_id: e.evse_id,
        energy_kwh: Number((demoState.energyKwh / 3).toFixed(3)),
        cost_tl: Number(((demoState.energyKwh / 3) * (demoState.spotPrice !== null ? demoState.spotPrice : (demoState.tariffRate || 3.2))).toFixed(2)),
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
        cost_tl: Number(((demoState.energyKwh / 3) * (demoState.spotPrice !== null ? demoState.spotPrice : (demoState.tariffRate || 3.2))).toFixed(2)),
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
      (async () => { try { const r = await window.fetch("/api/export/audit"); const d = await r.json(); downloadBlob("gridbalance_audit.json", JSON.stringify(d, null, 2), "application/json"); } catch (e) { downloadBlob("gridbalance_audit.json", JSON.stringify({ generated_at: new Date().toISOString(), mode: demoState.mode, alerts: demoState.alerts, sessions: buildSessionsList("/api/sessions") }, null, 2), "application/json"); } })();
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
    const id = decodeURIComponent(url.split("/")[3] || "");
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
    if (typeof addAlert === "function") addAlert("info", id, `Per-EVSE manual cap pinned to ${Number(pinned).toFixed(1)} A on ${id}.`);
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
    return { type: action, evse_id: ev.evse_id, ...(body.soc_pct != null ? { soc_pct: ev.soc_pct } : {}), ...(body.target_soc_pct != null ? { target_soc_pct: ev.target_soc_pct } : {}), ...(body.departure_minutes != null ? { departure_minutes: ev.departure_minutes } : {}), ...(body.priority != null ? { priority: ev.priority } : {}), ...(body.phases != null ? { phases: ev.phases } : {}), ...(body.assigned_phase != null && ["L1", "L2", "L3"].includes(body.assigned_phase) ? { assigned_phase: ev.assigned_phase } : {}), ...(action === "set_v2g" ? { v2g_enabled: ev.v2g_enabled, v2g_discharge_a: ev.v2g_discharge_a } : {}) };
  }

  function demoAnalytics(demoState, snap) {
    const s = snap || demoState.lastSnapshot || {}, eff = Number(s.effective_feeder_limit_a || demoNaturalLimit(demoState)), managed = Number(s.managed_total_a || 0), energy = Number(demoState.energyKwh || 0), volt = Number(demoState.voltageV || 400), sessions = buildDemoSessionsList(demoState, "/api/sessions");
    const phaseUtil = {}; PHASES.forEach((p) => { phaseUtil[p] = Number(Math.min(100, ((Number(s.phase_loads_a && s.phase_loads_a[p]) || 0) / Math.max(1, eff)) * 100).toFixed(1)); });
    return { peak_shaved_a: Number(Number(demoState.peakShavedA || 0).toFixed(2)), peak_shaved_kw: Number(((1.7320508075688772 * volt * Number(demoState.peakShavedA || 0)) / 1000).toFixed(2)), feeder_load_factor_pct: Number(Math.min(100, (managed / Math.max(1, eff)) * 100).toFixed(1)), active_chargers: demoState.evses.filter((e) => e.status === "charging").length, grid_quality_status: s.grid_quality_status || "nominal", total_energy_kwh: Number(energy.toFixed(3)), co2_avoided_kg: Number((energy * 0.42).toFixed(2)), co2_avoided_trees_eq: Number(((energy * 0.42) / 21).toFixed(3)), estimated_cost_saved_tl: Number(Number(demoState.costSavedTl || 0).toFixed(2)), phase_utilization_pct: phaseUtil, active_sessions: sessions.filter((r) => r.status === "active").length, completed_sessions: sessions.filter((r) => r.status === "completed").length, kpis: { exceedance_pct: 0.0, exceedance_count: 0, total_cycles: demoState.cycles, last_throttle_latency_ms: 0.4, avg_throttle_latency_ms: 0.4, night_utilization_pct: Number(demoState.nightUtilizationPct || 0), last_offline_recovery_s: null } };
  }
  function demoEpdkTariffs(demoState) {
    const rates = (demoState && demoState.tariffRates) || { off_peak: 1.85, standard: 3.2, peak: 4.9 };
    const tier = demoState && demoState.spotPrice !== null ? "spot" : ((demoState && demoState.tariffTier) || "standard");
    const activeRate = demoState && demoState.spotPrice !== null ? demoState.spotPrice : ((demoState && demoState.tariffRate) || rates.standard || 3.2);
    const peakRate = Number(rates.peak ?? 4.9), offRate = Number(rates.off_peak ?? 1.85);
    return { reference: "EPDK 3-Time ToU (TR)", co2_factor_kg_per_kwh: 0.42, active_tier: tier, active_rate_tl_per_kwh: activeRate,
      peak_vs_off_peak_savings_pct: Math.round((((peakRate - offRate) / Math.max(0.01, peakRate)) * 100) * 10) / 10,
      windows: { off_peak: { hours: "22:00-06:00", rate_tl_per_kwh: offRate }, standard: { hours: "06:00-17:00", rate_tl_per_kwh: Number(rates.standard ?? 3.2) }, peak: { hours: "17:00-22:00", rate_tl_per_kwh: peakRate } } };
  }
  function demoSummary(demoState, snap, version) {
    const s = snap || demoState.lastSnapshot || {}, evses = s.evses || demoState.evses || [], conn = evses.filter((e) => e.connected_vehicle);
    const avgSoc = conn.length ? Number((conn.reduce((a, e) => a + e.soc_pct, 0) / conn.length).toFixed(1)) : 0;
    const ready = conn.filter((e) => e.soc_pct >= (e.target_soc_pct || 80)).length, gross = Math.max(0.1, Number(s.base_load_a || 0) + Number(s.managed_ev_load_a || 0));
    const volt = Number(s.voltage_v || demoState.voltageV || 400), kw = (a) => Number(((1.7320508075688772 * volt * Number(a || 0)) / 1000).toFixed(2));
    return { version, active_scenario: s.active_scenario || demoState.scenario, dataset_hour: s.dataset_hour || demoState.datasetHour || null,
      allocation_mode: s.allocation_mode || demoState.mode, feeder_limit_a: Number(s.feeder_limit_a || demoState.feederLimitA || 100),
      effective_feeder_limit_a: Number(s.effective_feeder_limit_a || demoNaturalLimit(demoState)), managed_total_a: Number(s.managed_total_a || 0), base_load_a: Number(s.base_load_a || 0), headroom_a: Number(Math.max(0, Number(s.effective_feeder_limit_a || demoNaturalLimit(demoState)) - Number(s.managed_total_a || 0)).toFixed(2)), v2g_total_a: Number((s.v2g_total_a || 0).toFixed(2)),
      managed_power_kw: Number(s.managed_power_kw || 0), unmanaged_power_kw: Number(s.unmanaged_power_kw || 0), solar_kw: kw(s.solar_generation_a), solar_generation_a: Number(s.solar_generation_a || 0), bess_discharge_a: Number(s.bess_discharge_a || 0), bess_soc_pct: Number(s.bess_soc_pct || demoState.bessSoc || 80), net_base_load_a: Number(s.net_base_load_a || 0), net_base_kw: kw(s.net_base_load_a),
      solar_share_pct: Number(Math.min(100, (Number(s.solar_generation_a || 0) / gross) * 100).toFixed(1)), avg_soc_pct: avgSoc, ready_evs: ready,
      exceedance_pct: Number((s.kpis && s.kpis.exceedance_pct) || 0), co2_avoided_kg: Number((Number(s.total_energy_kwh || demoState.energyKwh || 0) * 0.42).toFixed(2)), co2_avoided_trees_eq: Number(((Number(s.total_energy_kwh || demoState.energyKwh || 0) * 0.42) / 21.0).toFixed(3)), peak_shaving_kw: Number(Math.max(0, Number(s.unmanaged_power_kw || 0) - Number(s.managed_power_kw || 0)).toFixed(2)), peak_shaved_a: Number(Number(demoState.peakShavedA || 0).toFixed(2)),
      grid_co2_kg_per_kwh: 0.42, estimated_cost_saved_tl: Number(Number(s.estimated_cost_saved_tl ?? demoState.costSavedTl ?? 0).toFixed(2)),
      active_chargers: evses.filter((e) => e.status === "charging").length, tariff_tier: s.tariff_tier || demoState.tariffTier || "standard", tariff_rate_per_kwh: Number(s.tariff_rate_per_kwh || demoState.tariffRate || 3.2), total_energy_kwh: Number(s.total_energy_kwh || demoState.energyKwh || 0), phase_loads_a: s.phase_loads_a || { L1: 0, L2: 0, L3: 0 }, auto_bess_enabled: Boolean(s.auto_bess_enabled), auto_thermal_enabled: Boolean(s.auto_thermal_enabled), phase_imbalance_a: Number(s.phase_imbalance_a || 0), mqtt_connected: true, agent_mode: s.agent_mode || demoState.agentMode || "shadow", agent_apply_count: Number(s.agent_apply_count || 0), agent_insight_count: (s.agent_insights || []).length, transformer_temp_c: Number(s.transformer_temp_c || demoState.tempC || 45), voltage_v: Number(s.voltage_v || demoState.voltageV || 400), frequency_hz: Number((50 - Math.max(0, (400 - Number(s.voltage_v || demoState.voltageV || 400)) * 0.005)).toFixed(2)), power_factor: 0.98 };
  }
  function demoEfficiency(demoState, snap, version) {
    const s = snap || demoState.lastSnapshot || {}, rates = demoState.tariffRates || { off_peak: 1.85, standard: 3.2, peak: 4.9 };
    const peakRate = Number(rates.peak ?? 4.9), offRate = Number(rates.off_peak ?? 1.85), gross = Math.max(0.1, Number(s.base_load_a || 0) + Number(s.managed_ev_load_a || 0));
    const shaved = Math.max(0, Number(s.unmanaged_power_kw || 0) - Number(s.managed_power_kw || 0));
    const lf = Math.min(100, (Number(s.managed_total_a || 0) / Math.max(1.0, demoNaturalLimit(demoState))) * 100);
    return { version, peak_shaving_kw: Number(shaved.toFixed(2)), load_factor_pct: Number(lf.toFixed(1)), solar_share_pct: Number(Math.min(100, (Number(s.solar_generation_a || 0) / gross) * 100).toFixed(1)), epdk_peak_savings_pct: Math.round((((peakRate - offRate) / Math.max(0.01, peakRate)) * 100) * 10) / 10, co2_avoided_kg: Number((Number(s.total_energy_kwh || demoState.energyKwh || 0) * 0.42).toFixed(2)),
      co2_avoided_trees_eq: Number(((Number(s.total_energy_kwh || demoState.energyKwh || 0) * 0.42) / 21.0).toFixed(3)),
      total_energy_kwh: Number(s.total_energy_kwh || demoState.energyKwh || 0), estimated_cost_saved_tl: Number(Number(s.estimated_cost_saved_tl ?? demoState.costSavedTl ?? 0).toFixed(2)), peak_shaved_a: Number(Number(demoState.peakShavedA || 0).toFixed(2)), managed_total_a: Number(s.managed_total_a || 0), headroom_a: Number(Math.max(0, demoNaturalLimit(demoState) - (s.base_load_a || 0)).toFixed(2)) };
  }
  function demoOverview(demoState, snap, version) {
    const summary = demoSummary(demoState, snap, version), eff = demoEfficiency(demoState, snap, version), epdk = demoEpdkTariffs(demoState);
    return { version, health_status: "ok", active_scenario: summary.active_scenario, dataset_hour: summary.dataset_hour,
      epdk_active_tier: epdk.active_tier, epdk_rate_tl_per_kwh: epdk.active_rate_tl_per_kwh, peak_shaving_kw: eff.peak_shaving_kw,
      solar_share_pct: summary.solar_share_pct, solar_generation_a: summary.solar_generation_a, bess_discharge_a: summary.bess_discharge_a, bess_soc_pct: summary.bess_soc_pct, net_base_load_a: summary.net_base_load_a, avg_soc_pct: summary.avg_soc_pct, ready_evs: summary.ready_evs, total_energy_kwh: summary.total_energy_kwh, exceedance_pct: summary.exceedance_pct, co2_avoided_kg: summary.co2_avoided_kg, co2_avoided_trees_eq: summary.co2_avoided_trees_eq, estimated_cost_saved_tl: summary.estimated_cost_saved_tl,
      managed_power_kw: summary.managed_power_kw, managed_total_a: summary.managed_total_a, base_load_a: summary.base_load_a, effective_feeder_limit_a: summary.effective_feeder_limit_a, v2g_total_a: Number((snap.v2g_total_a || 0).toFixed(2)), unmanaged_power_kw: summary.unmanaged_power_kw, headroom_a: Number(Math.max(0, (summary.feeder_limit_a || 100) - (summary.managed_total_a || 0)).toFixed(2)), phase_loads_a: summary.phase_loads_a, auto_bess_enabled: summary.auto_bess_enabled, auto_thermal_enabled: summary.auto_thermal_enabled, admin_override: Boolean(snap.admin_override), agent_apply_count: Number(snap.agent_apply_count || 0), agent_insight_count: (snap.agent_insights || []).length, peak_shaved_a: Number(Number(demoState.peakShavedA || 0).toFixed(2)), safety_margin_a: Number(demoSafetyMargin(demoState).toFixed(1)), phase_imbalance_a: summary.phase_imbalance_a, mqtt_connected: summary.mqtt_connected, agent_mode: summary.agent_mode, transformer_temp_c: summary.transformer_temp_c, voltage_v: summary.voltage_v, frequency_hz: Number((50 - Math.max(0, (400 - (summary.voltage_v || 400)) * 0.005)).toFixed(2)), power_factor: 0.98 };
  }
  function demoKpis(snap, version) {
    const k = (snap && snap.kpis) || {}, exceed = Number(k.exceedance_pct || 0), avgMs = Number(k.avg_throttle_latency_ms || 0);
    return { version, targets: { exceedance_pct: "<= 0.0%", throttle_latency_ms: "< 2000 ms", off_peak_utilization_pct: "> 90%", lwt_recovery_s: "< 6.0 s" },
      measured: { exceedance_pct: exceed, avg_throttle_latency_ms: avgMs, off_peak_utilization_pct: Number(k.night_utilization_pct || 0), lwt_recovery_s: (k.last_offline_recovery_s == null ? null : Number(k.last_offline_recovery_s)) },
      all_targets_met: exceed === 0 && avgMs < 2000 };
  }
  function demoSolarForecast(demoState, samples) {
    const list = Array.isArray(samples) && samples.length ? samples : [], volt = Number((demoState && demoState.voltageV) || 400);
    const kw = (a) => Number(((1.7320508075688772 * volt * Number(a || 0)) / 1000).toFixed(2)), idx = Number((demoState && demoState.datasetIdx) || 0) % Math.max(1, list.length);
    const peak = list.reduce((a, b) => (b.solar_a > a.solar_a ? b : a), list[0] || { hour: "12:00", solar_a: 27.4 });
    const next = [0, 1, 2].map((i) => { const r = list[(idx + i) % Math.max(1, list.length)] || { hour: "12:00", solar_a: 27.4 }; return { hour: r.hour, solar_a: r.solar_a, solar_kw: kw(r.solar_a) }; });
    return { peak_solar_hour: peak.hour, peak_solar_a: peak.solar_a, peak_solar_kw: kw(peak.solar_a), total_solar_kwh_24h: Number(list.reduce((a, r) => a + kw(r.solar_a), 0).toFixed(2)), next_intervals: next };
  }
  function demoTimeline(demoState, samples, version) {
    const rates = (demoState && demoState.tariffRates) || { off_peak: 1.85, standard: 3.2, peak: 4.9 }, volt = Number((demoState && demoState.voltageV) || 400), list = Array.isArray(samples) ? samples : [], budget = Number((demoState && demoState.feederLimitA) || 100) - demoSafetyMargin(demoState);
    const timeline = list.map((s) => {
      const hr = Number(String(s.hour || "12").split(":")[0]), tier = hr >= 22 || hr < 6 ? "off_peak" : hr >= 17 && hr < 22 ? "peak" : "standard";
      return { hour: s.hour, base_load_a: s.base_load_a, solar_a: s.solar_a, solar_kw: Number(((1.7320508075688772 * volt * s.solar_a) / 1000).toFixed(2)), epdk_tier: tier, rate_tl_per_kwh: Number(rates[tier] ?? 3.2), recommended_ev_cap_a: Number(Math.max(6, Math.min(96, budget - s.base_load_a + s.solar_a)).toFixed(1)) };
    });
    return { version, count: timeline.length, timeline };
  }
  function demoDatasetDetail(id, data) {
    const meta = { istanbul_campus: { site_name: "Istanbul Aydin Univ. Campus Feeder (Real Meter Profile)", interval_label: "30-min metered intervals (replayed at 2s/step)" }, uci_kaggle_24h: { dataset_id: "uci_kaggle_24h", site_name: "UCI / Kaggle Electric Power + Solar Plant 1 (24h Real Aggregate)", source: "uciml/electric-power-consumption-data-set + anikannal/solar-power-generation-data", co2_factor_kg_per_kwh: 0.42 }, smart_home_24h: { dataset_id: "smart_home_24h", site_name: "Kaggle Smart Home + Weather PV Cluster (24h Real Aggregate)", source: "taranvee/smart-home-dataset-with-weather-information", co2_factor_kg_per_kwh: 0.42 } };
    const key = data && data[id] ? id : "istanbul_campus";
    const kws = { uci_kaggle_24h: [16.49, 12.02, 11.1, 19.79, 36.53, 31.52, 30.18, 27.07, 23.72, 33.16, 47.48, 35.32], smart_home_24h: [23.36, 22.37, 22.11, 22.03, 22.47, 27.0, 31.76, 30.93, 23.36, 21.71, 20.64, 20.36, 21.15, 23.76, 31.13, 36.42, 40.02, 44.65, 45.08, 42.58, 43.57, 41.33, 35.69, 28.07] }[key];
    const samples = ((data && data[key]) || []).map((s, i) => kws ? { ...s, kw: kws[i] } : s);
    const fleet = key === "istanbul_campus" ? { "evse-1": { vehicle: "Togg T10X LR", battery_kwh: 88.5, phases: 3, initial_soc_pct: 24.0 }, "evse-2": { vehicle: "Tesla Model 3", battery_kwh: 60.0, phases: 3, initial_soc_pct: 38.0 }, "evse-3": { vehicle: "Renault Zoe R135", battery_kwh: 52.0, phases: 3, initial_soc_pct: 54.0 }, "evse-4": { vehicle: "BYD Atto 3", battery_kwh: 60.4, phases: 1, initial_soc_pct: 46.0 } } : null;
    return { ...meta[key], ...(fleet ? { ev_fleet: fleet } : {}), samples };
  }
  function demoForecast(demoState, snap) {
    const s = snap || demoState.lastSnapshot || {}, ef = Number(s.effective_feeder_limit_a || demoNaturalLimit(demoState)), net = Number(s.net_base_load_a || 0), mg = Number(s.safety_margin_a ?? demoSafetyMargin(demoState)), f = s.forecast || {};
    const p5 = Number(f.predicted_base_5m_a ?? net), p15 = Number(f.predicted_base_15m_a ?? net), h5 = Number(Math.max(0, ef - p5 - mg).toFixed(1)), h15 = Number(Math.max(0, ef - p15 - mg).toFixed(1));
    return { current_net_base_a: Number(net.toFixed(1)), predicted_base_5m_a: Number(p5.toFixed(1)), predicted_base_15m_a: Number(p15.toFixed(1)), predicted_headroom_5m_a: h5, predicted_headroom_15m_a: h15, congestion_risk: h5 < 18 ? "high" : h5 < 36 ? "medium" : "low", trend: f.trend || "stable", sample_count: Math.min(30, Number((s.kpis && s.kpis.total_cycles) || demoState.cycles || 0)) };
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
    demoEpdkTariffs,
    demoAnalytics,
    demoSummary,
    demoEfficiency,
    demoOverview,
    demoKpis,
    demoSolarForecast,
    demoTimeline,
    demoDatasetDetail,
    demoForecast,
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
