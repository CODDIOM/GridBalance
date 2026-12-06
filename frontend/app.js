// Chart.js & theme helpers are loaded from /static/chart.js

function updateDashboard(snap, skipChart = false) {
  window._lastSnapshot = snap;
  const mqttBadge = document.getElementById("mqtt-badge");
  mqttBadge.textContent = snap.mqtt_connected ? "MQTT v5: Online" : "MQTT v5: Offline";
  mqttBadge.className = `status-pill ${snap.mqtt_connected ? "online" : "offline"}`;

  document.getElementById("btn-mode-equal").classList.toggle("active", snap.allocation_mode === "equal");
  document.getElementById("btn-mode-priority").classList.toggle("active", snap.allocation_mode === "soc_priority");

  // KPIs
  document.getElementById("kpi-exceedance").textContent = `${snap.kpis.exceedance_pct.toFixed(1)}%`;
  document.getElementById("kpi-latency").textContent = `${snap.kpis.last_throttle_latency_ms.toFixed(1)} ms`;
  document.getElementById("kpi-utilization").textContent = `${snap.kpis.night_utilization_pct.toFixed(1)}%`;
  document.getElementById("kpi-recovery").textContent =
    snap.kpis.last_offline_recovery_s !== null ? `${snap.kpis.last_offline_recovery_s.toFixed(2)} s` : "-- s";

  // Feeder Overview
  document.getElementById("managed-total").textContent = snap.managed_total_a.toFixed(1);
  document.getElementById("unmanaged-total").textContent = `${snap.unmanaged_total_a.toFixed(1)} A`;
  document.getElementById("base-load").textContent = `${snap.base_load_a.toFixed(1)} A`;
  document.getElementById("ev-load").textContent = `${snap.managed_ev_load_a.toFixed(1)} A`;
  document.getElementById("headroom").textContent = `${snap.headroom_a.toFixed(1)} A`;
  document.getElementById("scenario-badge").textContent = `${snap.active_scenario}${snap.dataset_hour ? ` · ${snap.dataset_hour}` : ""}`;
  document.getElementById("tariff-badge").textContent = `${snap.tariff_tier} (${snap.tariff_rate_per_kwh.toFixed(2)} TL/kWh)`;
  document.getElementById("energy-kwh").textContent = `${snap.total_energy_kwh.toFixed(3)} kWh`;
  document.getElementById("eff-limit").textContent = `${snap.effective_feeder_limit_a.toFixed(1)} A`;
  const costSavedEl = document.getElementById("cost-saved");
  if (costSavedEl) costSavedEl.textContent = `${(snap.estimated_cost_saved_tl || 0).toFixed(2)} TL`;
  const peakShavedEl = document.getElementById("peak-shaved");
  if (peakShavedEl) {
    const shaved = Math.max(0, snap.unmanaged_total_a - snap.managed_total_a);
    peakShavedEl.textContent = `${shaved.toFixed(1)} A`;
  }
  if (snap.forecast && snap.forecast.predicted_base_5m_a !== undefined) {
    const f = snap.forecast;
    const fcEl = document.getElementById("forecast-pill");
    if (fcEl) {
      const riskLabel = typeof t === "function" ? t(`risk_${f.congestion_risk}`) : f.congestion_risk;
      fcEl.textContent = `${f.predicted_base_5m_a.toFixed(1)} / ${f.predicted_base_15m_a.toFixed(1)} A (${riskLabel})`;
      fcEl.style.color = f.congestion_risk === "high" ? "var(--red)" : f.congestion_risk === "medium" ? "var(--amber)" : "var(--teal)";
    }
  }
  document.getElementById("temp-label").textContent = `${snap.transformer_temp_c.toFixed(0)}°C`;
  const v = snap.voltage_v || 400.0;
  const vl = document.getElementById("voltage-label");
  const vs = document.getElementById("voltage-slider");
  if (vl) vl.textContent = `${v.toFixed(0)} V`;
  if (vs) vs.value = v;
  const pqb = document.getElementById("power-quality-badge");
  if (pqb) {
    const gqs = snap.grid_quality_status || (v < 380 ? "sag_derating" : v > 415 ? "swell_warning" : "nominal");
    const label = gqs === "sag_derating" ? "SAG DERATING" : gqs === "swell_warning" ? "SWELL WARN" : "NOMINAL";
    pqb.textContent = `${v.toFixed(0)} V · ${(snap.frequency_hz || 50.0).toFixed(2)} Hz · PF ${(snap.power_factor || 0.98).toFixed(2)} · ${label}`;
    pqb.style.color = gqs === "nominal" ? "var(--teal)" : gqs === "sag_derating" ? "var(--red)" : "var(--amber)";
  }
  const solarLabel = document.getElementById("solar-label");
  if (solarLabel) solarLabel.textContent = `${(snap.solar_generation_a || 0).toFixed(1)} A`;
  const bessLabel = document.getElementById("bess-label");
  if (bessLabel) bessLabel.textContent = `${(snap.bess_discharge_a || 0).toFixed(1)} A`;
  if (snap.phase_loads_a) {
    document.getElementById("phase-l1").textContent = `${snap.phase_loads_a.L1.toFixed(1)} A`;
    document.getElementById("phase-l2").textContent = `${snap.phase_loads_a.L2.toFixed(1)} A`;
    document.getElementById("phase-l3").textContent = `${snap.phase_loads_a.L3.toFixed(1)} A`;
    const imb = snap.phase_imbalance_a !== undefined
      ? snap.phase_imbalance_a
      : Math.max(snap.phase_loads_a.L1, snap.phase_loads_a.L2, snap.phase_loads_a.L3) - Math.min(snap.phase_loads_a.L1, snap.phase_loads_a.L2, snap.phase_loads_a.L3);
    const imbEl = document.getElementById("phase-imbalance-pill");
    if (imbEl) {
      imbEl.textContent = `${imb.toFixed(1)} A`;
      imbEl.style.color = imb > 20 ? "var(--red)" : "var(--teal)";
    }
  }
  const cmpEl = document.getElementById("compare-pill");
  if (cmpEl) {
    const tripSaved = snap.unmanaged_total_a > (snap.effective_feeder_limit_a || 100);
    cmpEl.textContent = `${snap.unmanaged_total_a.toFixed(0)} A (${(snap.unmanaged_power_kw || 0).toFixed(0)} kW) → ${snap.managed_total_a.toFixed(0)} A (${(snap.managed_power_kw || 0).toFixed(0)} kW) (${tripSaved ? "Trip Prevented" : "Safe"})`;
    cmpEl.style.color = tripSaved ? "var(--teal)" : "var(--text)";
  }
  window._autoBessEnabled = Boolean(snap.auto_bess_enabled);
  const autoBessBtn = document.getElementById("btn-auto-bess");
  if (autoBessBtn) {
    autoBessBtn.textContent = window._autoBessEnabled ? "Auto BESS: ON" : "Auto BESS: OFF";
    autoBessBtn.style.color = window._autoBessEnabled ? "var(--teal)" : "";
  }
  window._autoThermalEnabled = Boolean(snap.auto_thermal_enabled);
  const autoThermBtn = document.getElementById("btn-auto-thermal");
  if (autoThermBtn) {
    autoThermBtn.textContent = window._autoThermalEnabled ? "Auto Thermal: ON" : "Auto Thermal: OFF";
    autoThermBtn.style.color = window._autoThermalEnabled ? "var(--teal)" : "";
  }
  const bsl = document.getElementById("base-slider-label");
  const bs = document.getElementById("base-slider");
  if (bsl) bsl.textContent = `${snap.base_load_a.toFixed(1)} A`;
  if (bs) bs.value = snap.base_load_a;

  const netBase = snap.net_base_load_a !== undefined ? snap.net_base_load_a : snap.base_load_a;
  const basePct = Math.min(100, (netBase / snap.feeder_limit_a) * 100);
  const evPct = Math.min(100 - basePct, (snap.managed_ev_load_a / snap.feeder_limit_a) * 100);
  document.getElementById("feeder-base-bar").style.width = `${basePct}%`;
  document.getElementById("feeder-ev-bar").style.width = `${evPct}%`;

  const timerEl = document.getElementById("stress-timer");
  const summaryEl = document.getElementById("stress-summary");
  const stepperEl = document.getElementById("stress-stepper");
  if (snap.active_scenario === "stress_test_60s" && snap.scenario_elapsed_s !== null) {
    const el = snap.scenario_elapsed_s;
    timerEl.classList.remove("hidden");
    stepperEl.classList.remove("hidden");
    timerEl.textContent = `${Math.min(60, el).toFixed(0)}s / 60s`;

    const activeStep = el < 10 ? 1 : el < 30 ? 2 : el < 45 ? 3 : 4;
    for (let s = 1; s <= 4; s++) {
      document.getElementById(`step-${s}`).classList.toggle("active", s === activeStep);
    }

    if (el >= 60.0) {
      summaryEl.classList.remove("hidden");
      const latMs = snap.kpis.avg_throttle_latency_ms ?? snap.kpis.last_throttle_latency_ms ?? 0;
      document.getElementById("stress-summary-text").textContent =
        `Exceedance: ${snap.kpis.exceedance_pct.toFixed(1)}% | Avg Throttle Latency: ${latMs.toFixed(1)} ms | Energy Delivered: ${snap.total_energy_kwh.toFixed(3)} kWh | Est. Peak Savings: ${snap.estimated_cost_saved_tl.toFixed(2)} TL`;
    } else {
      summaryEl.classList.add("hidden");
    }
  } else {
    timerEl.classList.add("hidden");
    summaryEl.classList.add("hidden");
    stepperEl.classList.add("hidden");
  }

  // Radial SVG Gauge (arc length = 150.8)
  const gaugeArc = document.getElementById("gauge-arc");
  if (gaugeArc) {
    const ratio = Math.min(1, Math.max(0, snap.managed_total_a / snap.feeder_limit_a));
    gaugeArc.style.strokeDashoffset = (150.8 * (1 - ratio)).toFixed(1);
    gaugeArc.style.stroke =
      snap.managed_total_a > snap.effective_feeder_limit_a
        ? "var(--red)"
        : "url(#gaugeGrad)";
  }

  // Phase 14: Live Topology Flow
  const topoMeter = document.getElementById("topo-meter-val");
  if (topoMeter) {
    topoMeter.textContent = `400V · ${snap.base_load_a.toFixed(1)} A Base · ${snap.managed_total_a.toFixed(1)} A Total`;
  }
  const topoEvses = document.getElementById("topo-evses");
  if (topoEvses) {
    topoEvses.innerHTML = snap.evses
      .map((e) => `<span class="topo-chip ${e.status}">${e.evse_id.toUpperCase()} (${e.current_a.toFixed(0)}A)</span>`)
      .join("");
  }

  refreshSessions();

  // Chart update
  if (!skipChart) {
    const ts = new Date(snap.timestamp).toLocaleTimeString();
    labels.push(ts);
    managedSeries.push(snap.managed_total_a);
    unmanagedSeries.push(snap.unmanaged_total_a);
    baseSeries.push(snap.base_load_a);
    limitSeries.push(snap.feeder_limit_a);

    if (labels.length > MAX_POINTS) {
      labels.shift();
      managedSeries.shift();
      unmanagedSeries.shift();
      baseSeries.shift();
      limitSeries.shift();
    }
    feederChart.update();
  }
  if (typeof updateEvseBarChart === "function") {
    updateEvseBarChart(snap.evses);
  }

  // EVSE Cards
  const evseGrid = document.getElementById("evse-grid");
  evseGrid.innerHTML = snap.evses
    .map((e) => {
      const isOffline = e.status === "offline";
      const plugBtn = e.connected_vehicle
        ? `<button onclick="evseAction('${e.evse_id}', 'unplug')">${typeof t === "function" ? t("unplug_ev") : "Unplug EV"}</button>`
        : `<button onclick="evseAction('${e.evse_id}', 'plug')">${typeof t === "function" ? t("plug_ev") : "Plug EV"}</button>`;
      const netBtn = isOffline
        ? `<button onclick="evseAction('${e.evse_id}', 'reconnect')">${typeof t === "function" ? t("btn_reconnect") : "Reconnect"}</button>`
        : `<button class="btn-danger" onclick="evseAction('${e.evse_id}', 'disconnect')">${typeof t === "function" ? t("btn_drop_lwt") : "Drop (LWT)"}</button>`;

      const assignedPhase = e.assigned_phase || "L1";
      const phaseLabel = e.phases === 1 ? `1P-${assignedPhase}` : "3P";
      const phaseBtn = `<button onclick="togglePhase('${e.evse_id}', ${e.phases}, '${assignedPhase}')">${phaseLabel} &#8644;</button>`;
      const depMin = e.departure_minutes || 120;
      const targetSoc = e.target_soc_pct || 80;
      const urgentLabel = depMin <= 30 ? (typeof t === "function" ? t("btn_normal") : "Normal") : (typeof t === "function" ? t("btn_urgent") : "Urgent (30m)");
      const urgentBtn = `<button onclick="setUrgent('${e.evse_id}', ${depMin <= 30 ? 120 : 30})">${urgentLabel}</button>`;
      const v2gBtn = `<button onclick="toggleV2G('${e.evse_id}', ${!e.v2g_enabled})">${e.v2g_enabled ? "V2G: ON" : "V2G"}</button>`;
      const remoteLabel = e.connected_vehicle ? (typeof t === "function" ? t("btn_remote_stop") : "Remote Stop") : (typeof t === "function" ? t("btn_remote_start") : "Remote Start");
      const ocppRemoteBtn = `<button onclick="remoteStartStop('${e.evse_id}', ${e.connected_vehicle})">${remoteLabel}</button>`;
      const resetLabel = typeof t === "function" ? t("btn_reset") : "Reset";
      const resetBtn = `<button onclick="resetEVSE('${e.evse_id}')">${resetLabel}</button>`;
      const isVip = (e.priority || 1) >= 3;
      const prioBtn = `<button onclick="togglePriority('${e.evse_id}', ${isVip ? 1 : 3})">${isVip ? "VIP: ON" : "VIP"}</button>`;
      const faultBtn = `<button class="btn-danger" onclick="injectFault('${e.evse_id}', ${e.status !== "offline"})">${e.status === "offline" ? "Clear Fault" : "Fault"}</button>`;

      const DEFAULT_EV_MODELS = { "evse-1": "Togg T10X", "evse-2": "Tesla Model 3", "evse-3": "Renault Zoe", "evse-4": "BYD Atto 3" };
      window._evModels = window._evModels || { ...DEFAULT_EV_MODELS };
      const vehicleName = window._evModels[e.evse_id] || "";
      const presetOpts = ["Togg T10X", "Tesla Model 3", "Renault Zoe", "BYD Atto 3"]
        .map((m) => `<option value="${m}" ${vehicleName === m ? "selected" : ""}>${m}</option>`).join("");
      const presetSelect = `<select aria-label="EV Profile" onchange="plugPresetEV('${e.evse_id}', this.value)" style="font-size:0.72rem;padding:3px 6px;border-radius:6px;border:1px solid var(--border);background:var(--card-bg);color:var(--text);">${presetOpts}</select>`;

      const CAP_KWH = { "Togg T10X": 88.5, "Tesla Model 3": 60.0, "Renault Zoe": 52.0, "BYD Atto 3": 60.4 }[vehicleName] || 60.0;
      const etaTxt = e.power_kw > 0.2 && e.soc_pct < targetSoc ? ` · ETA ~${Math.max(1, Math.round((((targetSoc - e.soc_pct) / 100) * CAP_KWH) / e.power_kw * 60))}m` : "";
      return `
        <div class="evse-card">
          <div class="evse-header">
            <span class="evse-title">${e.evse_id.toUpperCase()} <span class="badge">${phaseLabel}</span>${isVip ? ' <span class="badge" style="color:var(--amber);">VIP</span>' : ''}${vehicleName ? ` <small style="color:var(--muted);font-weight:500;">· ${vehicleName}</small>` : ''}</span>
            <span class="evse-status status-${e.status}">${typeof t === "function" ? t(`status_${e.status}`) : e.status.replace("_", " ")}</span>
          </div>
          <div class="evse-metrics">
            <div><span class="evse-metric-label">${typeof t === "function" ? t("evse_current") : "Current"}</span><strong>${e.current_a.toFixed(1)} A</strong></div>
            <div><span class="evse-metric-label">${typeof t === "function" ? t("evse_power") : "Power"}</span><strong>${e.power_kw.toFixed(1)} kW</strong></div>
            <div><span class="evse-metric-label">${typeof t === "function" ? t("evse_cap") : "OCPP Cap"}</span><strong>${e.allocated_limit_a.toFixed(1)} A</strong></div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;font-size:0.75rem;margin-bottom:4px;">
              <span>SoC (Target ${targetSoc.toFixed(0)}% · ${depMin}m${etaTxt})</span><span>${e.soc_pct.toFixed(1)}%</span>
            </div>
            <div class="soc-bar-bg"><div class="soc-bar-fill" style="width:${e.soc_pct}%"></div></div>
          </div>
          <div class="evse-actions-primary">${presetSelect}${plugBtn}<button onclick="inspectOCPP('${e.evse_id}')">OCPP 1.6</button></div>
          <details class="evse-advanced"><summary>&#9881; ${typeof t === "function" ? (t("lang_code") === "tr" ? "Gelişmiş Kontroller" : "Advanced Controls") : "Advanced Controls"}</summary><div class="evse-actions">${phaseBtn}${prioBtn}${urgentBtn}<button onclick="toggleTargetSoC('${e.evse_id}', ${targetSoc >= 95 ? 80 : 100})">Target ${targetSoc >= 95 ? "80%" : "100%"}</button>${v2gBtn}${ocppRemoteBtn}${netBtn}${faultBtn}${resetBtn}</div></details>
        </div>
      `;
    })
    .join("");

  // Alerts
  const alertList = document.getElementById("alert-list");
  const filter = window._alertFilter || "all";
  const filteredAlerts = filter === "all" ? snap.alerts : snap.alerts.filter((a) => a.severity === filter);
  if (filteredAlerts.length > 0) {
    alertList.innerHTML = filteredAlerts
      .map(
        (a) => `
        <li class="alert-item ${a.severity}">
          <span class="alert-meta">${new Date(a.timestamp).toLocaleTimeString()} · ${a.source}</span>
          ${a.message}
        </li>`
      )
      .join("");
  } else {
    const emptyMsg = typeof t === "function" ? t("no_alerts") : "No alerts matching filter";
    alertList.innerHTML = `<li class="alert-item info">${emptyMsg} (${filter}).</li>`;
  }
}

async function inspectOCPP(evseId) {
  const res = await fetch(`/api/evse/${evseId}/ocpp`);
  const data = await res.json();
  document.getElementById("ocpp-modal-title").textContent = `${evseId.toUpperCase()} · OCPP 1.6 SetChargingProfile`;
  document.getElementById("ocpp-modal-body").textContent = JSON.stringify(data, null, 2);
  document.getElementById("ocpp-modal").showModal();
}

async function resetEVSE(evseId) {
  await fetch(`/api/evse/${evseId}/reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type: "Soft" }),
  });
}

async function togglePriority(evseId, priority) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_priority", priority }),
  });
}

async function setGridVoltage(voltage) {
  await fetch("/api/grid/voltage", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ voltage_v: Number(voltage) }),
  });
}

const postJSON = (url, data) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
const injectFault = (evseId, active) => fetch(`/api/evse/${evseId}/fault?active=${active}`, { method: "POST" });
const toggleAutoBess = () => fetch(`/api/bess/auto?enabled=${!Boolean(window._autoBessEnabled)}`, { method: "POST" });
const toggleAutoThermal = () => fetch(`/api/derating/auto?enabled=${!Boolean(window._autoThermalEnabled)}`, { method: "POST" });
const toggleTargetSoC = (evseId, targetSoc) => postJSON(`/api/evse/${evseId}/action`, { action: "set_schedule", target_soc_pct: targetSoc });
const autoBalancePhases = () => fetch("/api/phases/auto-balance", { method: "POST" });
const setDerating = (temp) => postJSON("/api/derating", { transformer_temp_c: Number(temp) });
const setSolar = (amps) => postJSON("/api/solar", { solar_generation_a: Number(amps) });

async function plugPresetEV(evseId, model) {
  const PRESET_SOC = { "Togg T10X": 24, "Tesla Model 3": 36, "Renault Zoe": 48, "BYD Atto 3": 19 };
  window._evModels = window._evModels || {};
  window._evModels[evseId] = model;
  await postJSON(`/api/evse/${evseId}/remote-start`, { idTag: "RFID-FLEET-01", connectorId: 1, vehicle_model: model, initial_soc: PRESET_SOC[model] || 30 });
}

const setBess = (amps) => postJSON("/api/bess", { bess_discharge_a: Number(amps) });

async function setMode(mode) {
  await fetch("/api/mode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode }),
  });
}

async function triggerScenario(scenario) {
  await fetch("/api/scenario", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario }),
  });
}

async function evseAction(evseId, action) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });
}

async function togglePhase(evseId, currentPhases, currentAssigned) {
  let phases = 1;
  let assigned_phase = "L1";
  if (currentPhases === 3) {
    phases = 1;
    assigned_phase = "L1";
  } else if (currentAssigned === "L1") {
    phases = 1;
    assigned_phase = "L2";
  } else if (currentAssigned === "L2") {
    phases = 1;
    assigned_phase = "L3";
  } else {
    phases = 3;
    assigned_phase = "L1";
  }
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_phase", phases, assigned_phase }),
  });
}

async function setUrgent(evseId, departure_minutes) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_schedule", target_soc_pct: 90.0, departure_minutes }),
  });
}

async function toggleV2G(evseId, v2g_enabled) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_v2g", v2g_enabled, v2g_discharge_a: v2g_enabled ? 10.0 : 0.0 }),
  });
}

async function remoteStartStop(evseId, isConnected) {
  const endpoint = isConnected ? `/api/evse/${evseId}/remote-stop` : `/api/evse/${evseId}/remote-start`;
  await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: isConnected ? undefined : JSON.stringify({ idTag: "RFID-UI-01", connectorId: 1 }),
  });
}

async function applySpotTariff() {
  const val = Number(document.getElementById("spot-price-input")?.value || 6.5);
  await fetch("/api/tariff/spot", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spot_price_tl: val }),
  });
}

async function resetSpotTariff() {
  await fetch("/api/tariff/spot", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spot_price_tl: null }),
  });
}

async function refreshSiteInfo() {
  try {
    const res = await fetch("/api/sites");
    const sites = await res.json();
    const sub = document.querySelector(".subtitle");
    if (sub && sites.length > 0) {
      sub.textContent = `${sites[0].name} · IEC 61851-1 · OCPP 1.6 · MQTT v5`;
    }
  } catch (_) {}
}

function setAlertFilter(severity, btn) {
  window._alertFilter = severity;
  document.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("active"));
  if (btn) btn.classList.add("active");
  if (window._lastSnapshot) updateDashboard(window._lastSnapshot, true);
}

function switchControlTab(tab) {
  const isScenarios = tab === "scenarios";
  document.getElementById("tab-panel-scenarios").classList.toggle("hidden", !isScenarios);
  document.getElementById("tab-panel-der").classList.toggle("hidden", isScenarios);
  document.getElementById("tab-btn-scenarios").classList.toggle("active", isScenarios);
  document.getElementById("tab-btn-der").classList.toggle("active", !isScenarios);
}

function switchPage(page, btn) {
  document.querySelectorAll(".view-section").forEach((el) => el.classList.add("hidden"));
  const target = document.getElementById(`view-${page}`);
  if (target) target.classList.remove("hidden");
  document.querySelectorAll(".nav-tab").forEach((el) => el.classList.remove("active"));
  if (btn) btn.classList.add("active");
  window.scrollTo({ top: 0, behavior: "instant" });
  if (page === "overview" && typeof feederChart !== "undefined") {
    feederChart.resize();
  }
  if (page === "chargers" && typeof evseBarChart !== "undefined" && evseBarChart) {
    evseBarChart.resize();
  }
}

async function clearAlerts() {
  await fetch("/api/alerts", { method: "DELETE" });
}

async function setSimSpeed(val) {
  const paused = val === "paused";
  const speed_multiplier = paused ? 1.0 : Number(val);
  await fetch("/api/sim/speed", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ speed_multiplier, paused }),
  });
}

async function setBaseLoad(val) {
  await fetch("/api/sim/base-load", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ base_load_a: Number(val) }),
  });
}

async function resetDemo() {
  await fetch("/api/reset-demo", { method: "POST" });
}

function connectWS() {
  if (window.IS_STATIC_PAGES && typeof window.startBrowserDemo === "function") {
    window.startBrowserDemo();
    return;
  }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  const wsBadge = document.getElementById("ws-badge");

  ws.onopen = () => {
    wsBadge.textContent = "WS: Live (2s)";
    wsBadge.className = "status-pill online";
  };
  ws.onmessage = (ev) => updateDashboard(JSON.parse(ev.data));
  ws.onclose = () => {
    wsBadge.textContent = "WS: Reconnecting";
    wsBadge.className = "status-pill offline";
    setTimeout(connectWS, 2000);
  };
}

// Theme initialized in chart.js (defaults to modern Light theme)
refreshSiteInfo();
connectWS();
document.addEventListener("keydown", (ev) => {
  if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName)) return;
  const tabs = document.querySelectorAll(".nav-tab");
  if (ev.key === "1" && tabs[0]) switchPage("overview", tabs[0]);
  else if (ev.key === "2" && tabs[1]) switchPage("chargers", tabs[1]);
  else if (ev.key === "3" && tabs[2]) switchPage("audit", tabs[2]);
  else if (ev.key.toLowerCase() === "p") window.print();
});
