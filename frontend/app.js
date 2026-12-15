// Chart.js & theme helpers are loaded from /static/chart.js

function updateDashboard(snap, skipChart = false) {
  window._lastSnapshot = snap;
  if (typeof renderAgentPanel === "function") renderAgentPanel(snap);
  if (typeof renderAgentLab === "function") renderAgentLab(snap);
  const mqttBadge = document.getElementById("mqtt-badge");
  mqttBadge.textContent = snap.mqtt_connected ? "MQTT v5: Online" : "MQTT v5: Offline";
  mqttBadge.className = `status-pill ${snap.mqtt_connected ? "online" : "offline"}`;

  document.getElementById("btn-mode-equal").classList.toggle("active", snap.allocation_mode === "equal");
  document.getElementById("btn-mode-priority").classList.toggle("active", snap.allocation_mode === "soc_priority");
  window._autopilotEnabled = Boolean(
    snap.allocation_mode === "soc_priority" && snap.auto_bess_enabled && snap.auto_thermal_enabled && (snap.agent_mode || "shadow") === "auto"
  );
  const modeSwitch = document.querySelector(".topbar .mode-switch");
  if (modeSwitch) modeSwitch.classList.toggle("autopilot-locked", window._autopilotEnabled);
  const autoBtn = document.getElementById("btn-autopilot");
  if (autoBtn) {
    autoBtn.classList.toggle("active", window._autopilotEnabled);
    const onLbl = typeof t === "function" ? t("btn_autopilot_on") : "⚡ Autopilot: ON";
    const offLbl = typeof t === "function" ? t("btn_autopilot_off") : "Autopilot: OFF";
    autoBtn.textContent = window._autopilotEnabled ? onLbl : offLbl;
  }

  // KPIs (guarded if KPI summary strip is omitted on Overview; mirrored in Audit SLA panel)
  const kpiExc = document.getElementById("kpi-exceedance");
  if (kpiExc) kpiExc.textContent = `${snap.kpis.exceedance_pct.toFixed(1)}%`;
  const kpiLat = document.getElementById("kpi-latency");
  if (kpiLat) kpiLat.textContent = `${snap.kpis.last_throttle_latency_ms.toFixed(1)} ms`;
  const kpiUtil = document.getElementById("kpi-utilization");
  if (kpiUtil) kpiUtil.textContent = `${snap.kpis.night_utilization_pct.toFixed(1)}%`;
  const kpiRec = document.getElementById("kpi-recovery");
  if (kpiRec) {
    kpiRec.textContent =
      snap.kpis.last_offline_recovery_s !== null ? `${snap.kpis.last_offline_recovery_s.toFixed(2)} s` : "-- s";
  }

  // Feeder Overview
  document.getElementById("managed-total").textContent = snap.managed_total_a.toFixed(1);
  document.getElementById("unmanaged-total").textContent = `${snap.unmanaged_total_a.toFixed(1)} A`;
  document.getElementById("base-load").textContent = `${snap.base_load_a.toFixed(1)} A`;
  document.getElementById("ev-load").textContent = `${snap.managed_ev_load_a.toFixed(1)} A`;
  document.getElementById("headroom").textContent = `${snap.headroom_a.toFixed(1)} A`;
  const isTr = typeof t === "function" && t("lang_code") === "tr";
  const feederLim = Math.round(snap.feeder_limit_a || 100);
  const fHdr = document.querySelector(".feeder-card .card-header h2");
  if (fHdr) fHdr.textContent = `${feederLim} A ${isTr ? "Bina Ana Besleyicisi" : "Building Feeder"}`;
  window._lastFeederLimitA = feederLim;
  const safeCap = feederLim - 1;
  document.querySelectorAll("[data-i18n='live_loop_badge']").forEach((el) => { el.textContent = isTr ? `● Canlı 2sn Döngü · ≤ ${safeCap} A` : `● Live 2s Loop · ≤ ${safeCap} A`; });
  document.querySelectorAll("[data-i18n='sla_cap']").forEach((el) => { el.textContent = isTr ? `Şebeke Sınırı (≤ ${safeCap} A)` : `Feeder Cap Guard (≤ ${safeCap} A)`; });
  const SCEN_MAP = isTr
    ? { daytime_peak: "Gündüz Piki", off_peak_night: "Gece Tarifesi", hvac_surge: "Klima Pik Yükü", floor_6a_test: "6A Koruma", stress_test_60s: "60sn Stres", daily_24h_cycle: "24s Döngü", real_data_replay: "Gerçek Veri" }
    : { daytime_peak: "Daytime Peak", off_peak_night: "Off-Peak Night", hvac_surge: "HVAC Surge", floor_6a_test: "6A Floor", stress_test_60s: "60s Stress", daily_24h_cycle: "24h Cycle", real_data_replay: "Real Dataset" };
  const TIER_MAP = isTr ? { off_peak: "Gece", standard: "Gündüz", peak: "Puant", spot: "Spot" } : { off_peak: "Off-Peak", standard: "Standard", peak: "Peak", spot: "Spot" };
  const scenText = SCEN_MAP[snap.active_scenario] || snap.active_scenario.replace(/_/g, " ");
  document.getElementById("scenario-badge").textContent = `${scenText}${snap.dataset_hour ? ` · ${snap.dataset_hour}` : ""}`;
  document.getElementById("tariff-badge").textContent = `${TIER_MAP[snap.tariff_tier] || snap.tariff_tier} (${snap.tariff_rate_per_kwh.toFixed(2)} TL/kWh)`;
  const billTariff = document.getElementById("bill-tariff-tier");
  if (billTariff) billTariff.textContent = `${TIER_MAP[snap.tariff_tier] || snap.tariff_tier} (${snap.tariff_rate_per_kwh.toFixed(2)} TL)`;
  const slaCap = document.getElementById("sla-cap-val");
  if (slaCap) slaCap.textContent = `${snap.kpis.exceedance_pct.toFixed(1)}% ${isTr ? "Aşım" : "Exceed"}`;
  const slaLat = document.getElementById("sla-lat-val");
  if (slaLat) slaLat.textContent = `${snap.kpis.last_throttle_latency_ms.toFixed(1)} ms`;
  const slaUtil = document.getElementById("sla-util-val");
  if (slaUtil) slaUtil.textContent = `${snap.kpis.night_utilization_pct.toFixed(1)}%`;
  const slaUtilBar = document.getElementById("sla-util-bar");
  if (slaUtilBar) slaUtilBar.style.width = `${Math.min(100, snap.kpis.night_utilization_pct).toFixed(0)}%`;
  const slaLwt = document.getElementById("sla-lwt-val");
  if (slaLwt) slaLwt.textContent = snap.kpis.last_offline_recovery_s !== null ? `${snap.kpis.last_offline_recovery_s.toFixed(2)} s` : "0.12 s";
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
  const tempVal = snap.transformer_temp_c || 45.0;
  const effLim = snap.effective_feeder_limit_a || snap.feeder_limit_a || 100.0;
  document.getElementById("temp-label").textContent = `${tempVal.toFixed(0)}°C`;
  const tempSlider = document.getElementById("temp-slider");
  if (tempSlider) tempSlider.value = tempVal;
  const derTemp = document.getElementById("der-live-temp");
  if (derTemp) derTemp.textContent = `${tempVal.toFixed(1)}°C`;
  const derLimNote = document.getElementById("der-limit-note");
  if (derLimNote) derLimNote.textContent = `Cap: ${effLim.toFixed(1)} A`;
  const derTempBadge = document.getElementById("der-badge-temp");
  const derTempCard = document.getElementById("der-card-temp");
  if (derTempBadge && derTempCard) {
    derTempCard.classList.remove("der-card-warn", "der-card-crit");
    if (tempVal >= 85) {
      derTempBadge.textContent = "THERMAL GUARD";
      derTempCard.classList.add("der-card-crit");
    } else if (tempVal > 65) {
      derTempBadge.textContent = "DERATING >65°C";
      derTempCard.classList.add("der-card-warn");
    } else {
      derTempBadge.textContent = snap.auto_thermal_enabled ? "NOMINAL · AUTO" : "NOMINAL";
    }
  }
  const v = snap.voltage_v || 400.0;
  const vl = document.getElementById("voltage-label");
  const vs = document.getElementById("voltage-slider");
  if (vl) vl.textContent = `${v.toFixed(0)} V`;
  if (vs) vs.value = v;
  const derVolt = document.getElementById("der-live-volt");
  if (derVolt) derVolt.textContent = `${v.toFixed(0)} V`;
  const derVoltNote = document.getElementById("der-volt-note");
  if (derVoltNote) derVoltNote.textContent = `${(snap.frequency_hz || 50.0).toFixed(2)} Hz · PF ${(snap.power_factor || 0.98).toFixed(2)}`;
  const gqs = snap.grid_quality_status || (v < 380 ? "sag_derating" : v > 415 ? "swell_warning" : "nominal");
  const derVoltBadge = document.getElementById("der-badge-volt");
  const derVoltCard = document.getElementById("der-card-volt");
  if (derVoltBadge && derVoltCard) {
    derVoltCard.classList.remove("der-card-warn", "der-card-crit");
    derVoltBadge.textContent = gqs === "sag_derating" ? "SAG DERATING" : gqs === "swell_warning" ? "SWELL WARN" : "NOMINAL · AUTO";
    if (gqs === "sag_derating") derVoltCard.classList.add("der-card-crit");
    else if (gqs === "swell_warning") derVoltCard.classList.add("der-card-warn");
  }
  const pqb = document.getElementById("power-quality-badge");
  if (pqb) {
    const label = gqs === "sag_derating" ? "SAG DERATING" : gqs === "swell_warning" ? "SWELL WARN" : "NOMINAL";
    pqb.textContent = `${v.toFixed(0)} V · ${(snap.frequency_hz || 50.0).toFixed(2)} Hz · PF ${(snap.power_factor || 0.98).toFixed(2)} · ${label}`;
    pqb.style.color = gqs === "nominal" ? "var(--teal)" : gqs === "sag_derating" ? "var(--red)" : "var(--amber)";
  }
  const solarA = snap.solar_generation_a || 0;
  const solarLabel = document.getElementById("solar-label");
  if (solarLabel) solarLabel.textContent = `${solarA.toFixed(1)} A`;
  const solarSlider = document.getElementById("solar-slider");
  if (solarSlider) solarSlider.value = Math.min(30, solarA);
  const derSolar = document.getElementById("der-live-solar");
  if (derSolar) derSolar.textContent = `${solarA.toFixed(1)} A`;
  const derSolarKw = document.getElementById("der-solar-kw");
  if (derSolarKw) derSolarKw.textContent = `${((1.7320508 * v * solarA * 0.98) / 1000).toFixed(1)} kW`;
  const bessA = snap.bess_discharge_a || 0;
  const bessLabel = document.getElementById("bess-label");
  if (bessLabel) bessLabel.textContent = `${bessA.toFixed(1)} A`;
  const bessSlider = document.getElementById("bess-slider");
  if (bessSlider) bessSlider.value = Math.min(20, bessA);
  const derBess = document.getElementById("der-live-bess");
  if (derBess) derBess.textContent = `${bessA.toFixed(1)} A`;
  const derBessSoc = document.getElementById("der-bess-soc");
  if (derBessSoc && snap.bess_soc_pct !== undefined) derBessSoc.textContent = `SoC ${snap.bess_soc_pct.toFixed(0)}%`;
  const derBessBadge = document.getElementById("der-badge-bess");
  if (derBessBadge) derBessBadge.textContent = bessA > 0.1 ? "PEAK SHAVING" : snap.auto_bess_enabled ? "AUTO STANDBY" : "MANUAL";
  if (snap.phase_loads_a) {
    ["L1", "L2", "L3"].forEach((ph) => {
      const val = snap.phase_loads_a[ph];
      const lbl = document.getElementById(`phase-${ph.toLowerCase()}`);
      if (lbl) lbl.textContent = `${val.toFixed(1)} A`;
      const bar = document.getElementById(`phase-${ph.toLowerCase()}-bar`);
      if (bar) {
        bar.style.width = `${Math.min(100, Math.max(0, val)).toFixed(1)}%`;
        bar.style.background = val > 95 ? "var(--red)" : val > 80 ? "var(--amber)" : "linear-gradient(90deg, var(--teal), var(--blue))";
      }
    });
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
    cmpEl.textContent = `${snap.unmanaged_total_a.toFixed(0)} A (${(snap.unmanaged_power_kw || 0).toFixed(0)} kW) → ${snap.managed_total_a.toFixed(0)} A (${(snap.managed_power_kw || 0).toFixed(0)} kW) (${tripSaved ? (isTr ? "Açma Önlendi" : "Trip Prevented") : (isTr ? "Güvenli" : "Safe")})`;
    cmpEl.style.color = tripSaved ? "var(--teal)" : "var(--text)";
  }
  window._autoBessEnabled = Boolean(snap.auto_bess_enabled);
  const autoBessBtn = document.getElementById("btn-auto-bess");
  if (autoBessBtn) {
    autoBessBtn.textContent = typeof t === "function" ? t(window._autoBessEnabled ? "btn_auto_bess_on" : "btn_auto_bess") : (window._autoBessEnabled ? "Auto BESS: ON" : "Auto BESS: OFF");
    autoBessBtn.style.color = window._autoBessEnabled ? "var(--teal)" : "";
  }
  window._autoThermalEnabled = Boolean(snap.auto_thermal_enabled);
  const autoThermBtn = document.getElementById("btn-auto-thermal");
  if (autoThermBtn) {
    autoThermBtn.textContent = typeof t === "function" ? t(window._autoThermalEnabled ? "btn_auto_thermal_on" : "btn_auto_thermal") : (window._autoThermalEnabled ? "Auto Thermal: ON" : "Auto Thermal: OFF");
    autoThermBtn.style.color = window._autoThermalEnabled ? "var(--teal)" : "";
  }
  const bsl = document.getElementById("base-slider-label");
  const bs = document.getElementById("base-slider");
  if (bsl) bsl.textContent = `${snap.base_load_a.toFixed(1)} A`;
  if (bs) { bs.max = Math.max(95, feederLim - 5); bs.value = snap.base_load_a; }
  const obsl = document.getElementById("overview-base-label");
  const obs = document.getElementById("overview-base-slider");
  if (obsl) obsl.textContent = `${snap.base_load_a.toFixed(1)} A`;
  if (obs) { obs.max = Math.max(95, feederLim - 5); obs.value = snap.base_load_a; }
  const wCap = document.getElementById("agent-whatif-cap");
  if (wCap) wCap.max = Math.max(99, feederLim - 1);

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

  // Phase 14: Live Interactive Topology Flow
  const topoMeter = document.getElementById("topo-meter-val");
  if (topoMeter) {
    topoMeter.textContent = `${v.toFixed(0)}V · ${netBase.toFixed(1)} A Net · ${snap.managed_total_a.toFixed(1)} A Total`;
  }
  const topoCore = document.getElementById("topo-core-val");
  if (topoCore) {
    const modeShort = snap.allocation_mode === "equal" ? (isTr ? "Eşit" : "Equal") : "SoC";
    topoCore.textContent = `${effLim.toFixed(0)}A ${isTr ? "Sınır" : "Cap"} · ${snap.headroom_a.toFixed(1)}A ${isTr ? "Boşluk" : "EV Cap"} · ${modeShort}`;
  }
  const topoEvses = document.getElementById("topo-evses");
  if (topoEvses) {
    topoEvses.innerHTML = snap.evses
      .map((e) => {
        const idUp = e.evse_id.toUpperCase();
        const label = e.status === "offline" ? `${idUp} (${isTr ? "Çevrimdışı" : "Offline"})`
          : !e.connected_vehicle ? `${idUp} (${isTr ? "Boş +Bağla" : "Idle +Plug"})`
          : e.status === "paused_by_lb" ? `${idUp} (0A · ${isTr ? "Bekleme" : "Paused"})`
          : `${idUp} (${e.current_a.toFixed(0)}A)`;
        const hint = e.status === "offline" ? (isTr ? "Tıkla: Tekrar Bağla" : "Click: Reconnect")
          : e.connected_vehicle ? (isTr ? "Tıkla: Aracı Ayır" : "Click: Unplug EV")
          : (isTr ? "Tıkla: Araç Bağla" : "Click: Plug EV");
        return `<button type="button" class="topo-chip ${e.status}" title="${hint}" onclick="toggleTopoEvse('${e.evse_id}', ${e.connected_vehicle}, '${e.status}')">${label}</button>`;
      })
      .join("");
  }

  const pFleetBadge = document.getElementById("portal-fleet-badge");
  const pFleetBody = document.getElementById("portal-fleet-body");
  if (pFleetBadge && pFleetBody) {
    const activeCnt = snap.evses.filter((e) => e.connected_vehicle).length;
    const totalKw = snap.evses.reduce((s, e) => s + (e.power_kw || 0), 0);
    pFleetBadge.textContent = `${activeCnt} / ${snap.evses.length} ${isTr ? "Bağlı" : "Active"} · ${totalKw.toFixed(1)} kW`;
    pFleetBody.innerHTML = snap.evses.map((e) => `<span><strong>${e.evse_id.toUpperCase()}</strong> ${e.connected_vehicle ? `${e.current_a.toFixed(0)}A (${e.soc_pct.toFixed(0)}%)` : (isTr ? "Boş" : "Idle")}</span>`).join("");
  }
  const pDerBadge = document.getElementById("portal-der-badge");
  const pDerBody = document.getElementById("portal-der-body");
  if (pDerBadge && pDerBody) {
    const v2gA = Number(snap.v2g_total_a || 0);
    pDerBadge.textContent = tempVal >= 85 ? "THERMAL GUARD" : tempVal > 65 ? "DERATING >65°C" : v2gA > 0 ? (isTr ? "V2G + OTO" : "V2G ACTIVE") : (isTr ? "OTOMATİK KORUMA" : "AUTO NOMINAL");
    const v2gChip = v2gA > 0 ? `<span>V2G: <strong>${v2gA.toFixed(1)}A</strong></span>` : "";
    pDerBody.innerHTML = `<span>Trafo: <strong>${tempVal.toFixed(1)}°C</strong></span><span>${isTr ? "Gerilim" : "Grid"}: <strong>${v.toFixed(0)}V</strong></span><span>Solar: <strong>${solarA.toFixed(1)}A</strong></span><span>BESS: <strong>${bessA.toFixed(1)}A</strong></span>${v2gChip}`;
  }
  const pAuditBody = document.getElementById("portal-audit-body");
  if (pAuditBody) {
    const co2 = (snap.total_energy_kwh * 0.42).toFixed(2);
    const shavedKw = Math.max(0, (snap.unmanaged_power_kw || 0) - (snap.managed_power_kw || 0));
    const shavedTxt = shavedKw > 0.05 ? `−${shavedKw.toFixed(1)} kW` : "0.0 kW";
    const lastAlert = snap.alerts && snap.alerts[0] ? snap.alerts[0].message : (isTr ? "Sistem kararlı" : "System nominal");
    pAuditBody.innerHTML = `<span>${isTr ? "Tasarruf" : "Saved"}: <strong>${(snap.estimated_cost_saved_tl || 0).toFixed(2)} TL</strong></span><span>${isTr ? "Kesilen" : "Shaved"}: <strong>${shavedTxt}</strong></span><span>CO₂: <strong>${co2} kg</strong></span><span class="portal-alert-snip">${lastAlert}</span>`;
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
    feederChart.data.datasets[0].label = isTr ? `Şalter Sınırı (${Math.round(snap.feeder_limit_a || 100)} A)` : `Breaker Limit (${Math.round(snap.feeder_limit_a || 100)} A)`;
    feederChart.options.scales.y.max = Math.max(170, Math.ceil((Math.max(snap.feeder_limit_a || 100, snap.unmanaged_total_a || 100) * 1.12) / 10) * 10);
    feederChart.update();
  }
  if (typeof updateEvseBarChart === "function") {
    updateEvseBarChart(snap.evses);
  }
  if (typeof updatePortalCharts === "function") {
    updatePortalCharts(snap);
  }

  // EVSE Cards (update in-place so open EV <select> dropdowns & <details> survive 2s refreshes)
  const evseGrid = document.getElementById("evse-grid");
  window._openEvseAdvanced = window._openEvseAdvanced || new Set();
  evseGrid.querySelectorAll("details.evse-advanced[data-evse]").forEach((el) => {
    if (el.open) window._openEvseAdvanced.add(el.dataset.evse);
    else window._openEvseAdvanced.delete(el.dataset.evse);
  });
  const canPatch = evseGrid.children.length === snap.evses.length
    && snap.evses.every((e) => Boolean(evseGrid.querySelector(`.evse-card[data-evse="${e.evse_id}"]`)));
  const rankOrder = [...snap.evses]
    .filter((x) => x.connected_vehicle && x.status !== "offline")
    .sort((a, b) => (b.priority || 1) - (a.priority || 1) || (a.departure_minutes || 120) - (b.departure_minutes || 120) || (a.soc_pct || 0) - (b.soc_pct || 0));
  const rankMap = Object.fromEntries(rankOrder.map((x, idx) => [x.evse_id, idx + 1]));
  const cardsHtml = snap.evses.map((e) => {
      const isOffline = e.status === "offline";
      const plugText = e.connected_vehicle ? (typeof t === "function" ? t("unplug_ev") : "Unplug EV") : (typeof t === "function" ? t("plug_ev") : "Plug EV");
      const plugAction = e.connected_vehicle ? "unplug" : "plug";
      const plugBtn = `<button onclick="evseAction('${e.evse_id}', '${plugAction}')">${plugText}</button>`;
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
      const faultBtn = `<button class="btn-danger" onclick="injectFault('${e.evse_id}', ${e.status !== "offline"})">${e.status === "offline" ? (isTr ? "Arıza Gider" : "Clear Fault") : (isTr ? "Arıza" : "Fault")}</button>`;

      const DEFAULT_EV_MODELS = { "evse-1": "Togg T10X", "evse-2": "Tesla Model 3", "evse-3": "Renault Zoe", "evse-4": "BYD Atto 3" };
      window._evModels = window._evModels || { ...DEFAULT_EV_MODELS };
      const vehicleName = window._evModels[e.evse_id] || "";
      const catalog = window.EV_VEHICLE_CATALOG || {};
      const modelList = Object.keys(catalog).length ? Object.keys(catalog) : ["Togg T10X", "Tesla Model 3", "Renault Zoe", "BYD Atto 3"];
      if (vehicleName && !modelList.includes(vehicleName)) modelList.unshift(vehicleName);
      const customLbl = typeof t === "function" && t("lang_code") === "tr" ? "+ Özel Araç (kWh)..." : "+ Custom EV (kWh)...";
      const presetOpts = modelList.map((m) => `<option value="${m}" ${vehicleName === m ? "selected" : ""}>${m}</option>`).join("")
        + `<option value="__custom__">${customLbl}</option>`;
      const presetSelect = `<select aria-label="EV Profile" onchange="plugPresetEV('${e.evse_id}', this.value)" style="font-size:0.72rem;padding:3px 6px;border-radius:6px;border:1px solid var(--border);background:var(--card-bg);color:var(--text);">${presetOpts}</select>`;

      const BASE_CAP_KWH = { "Togg T10X": 88.5, "Tesla Model 3": 60.0, "Renault Zoe": 52.0, "BYD Atto 3": 60.4 };
      const CAP_KWH = ((window._customEvCaps || {})[e.evse_id]) || (catalog[vehicleName]?.battery_kwh) || BASE_CAP_KWH[vehicleName] || 60.0;
      const etaTxt = e.power_kw > 0.2 && e.soc_pct < targetSoc ? ` · ${isTr ? "Kalan ~" : "ETA ~"}${Math.max(1, Math.round((((targetSoc - e.soc_pct) / 100) * CAP_KWH) / e.power_kw * 60))}m` : "";
      const isThermalGuard = (snap.transformer_temp_c || 45) > 65;
      const dlmLabel = isThermalGuard ? "Thermal" : "DLM Cap";
      const dlmPill = e.connected_vehicle && e.status === "charging" && e.allocated_limit_a < 31.5
        ? `<span class="evse-dlm-pill ${isThermalGuard ? "warn" : ""}">${dlmLabel} ${e.allocated_limit_a.toFixed(1)}A</span>`
        : "";
      const pwmPct = e.connected_vehicle && e.current_a >= 6 ? Math.round(e.current_a / 0.6) : 0;
      const pwmTag = pwmPct > 0 ? `<small class="pwm-tag">${pwmPct}% PWM</small>` : "";
      const queuePill = e.status === "paused_by_lb"
        ? `<span class="evse-queue-pill queued">${isTr ? "Sırada · 6A Koruma" : "Queued · 6A Guard"}</span>`
        : e.v2g_enabled
          ? `<span class="evse-queue-pill v2g">V2G</span>`
          : (snap.allocation_mode === "soc_priority" && rankMap[e.evse_id]
            ? `<span class="evse-queue-pill rank">#${rankMap[e.evse_id]}</span>`
            : "");
      const headerHtml = `<span class="evse-title">${e.evse_id.toUpperCase()} <span class="badge">${phaseLabel}</span>${isVip ? ' <span class="badge" style="color:var(--amber);">VIP</span>' : ''}${queuePill}${dlmPill}${vehicleName ? `<small class="evse-model-tag">${vehicleName}</small>` : ''}</span><span class="evse-status status-${e.status}">${typeof t === "function" ? t(`status_${e.status}`) : e.status.replace("_", " ")}</span>`;
      const metricsHtml = `<div><span class="evse-metric-label">${typeof t === "function" ? t("evse_current") : "Current"}</span><strong>${e.current_a.toFixed(1)} A ${pwmTag}</strong></div><div><span class="evse-metric-label">${typeof t === "function" ? t("evse_power") : "Power"}</span><strong>${e.power_kw.toFixed(1)} kW</strong></div><div><span class="evse-metric-label">${typeof t === "function" ? t("evse_cap") : "OCPP Cap"}</span><strong>${e.allocated_limit_a.toFixed(1)} A</strong></div>`;
      const socHtml = `<div style="display:flex;justify-content:space-between;font-size:0.75rem;margin-bottom:4px;"><span>SoC (${isTr ? "Hedef" : "Target"} ${targetSoc.toFixed(0)}% · ${depMin}m${etaTxt})</span><span>${e.soc_pct.toFixed(1)}%</span></div><div class="soc-bar-bg"><div class="soc-bar-fill" style="width:${e.soc_pct}%"></div></div>`;
      const advSummary = `&#9881; ${isTr ? "Gelişmiş Kontroller" : "Advanced Controls"}`;
      const advActions = `${phaseBtn}${prioBtn}${urgentBtn}<button onclick="toggleTargetSoC('${e.evse_id}', ${targetSoc >= 95 ? 80 : 100})">${isTr ? "Hedef" : "Target"} ${targetSoc >= 95 ? "80%" : "100%"}</button>${v2gBtn}${ocppRemoteBtn}${netBtn}${faultBtn}${resetBtn}`;

      if (canPatch) {
        const card = evseGrid.querySelector(`.evse-card[data-evse="${e.evse_id}"]`);
        card.className = `evse-card ${e.status || "idle"}`;
        card.querySelector(".evse-header").innerHTML = headerHtml;
        card.querySelector(".evse-metrics").innerHTML = metricsHtml;
        card.querySelector(".evse-soc-wrap").innerHTML = socHtml;
        const primary = card.querySelector(".evse-actions-primary");
        const sel = primary?.querySelector("select");
        if (sel && document.activeElement !== sel) {
          const sig = `${modelList.join("|")}::${customLbl}`;
          if (sel.dataset.sig !== sig) { sel.innerHTML = presetOpts; sel.dataset.sig = sig; }
          if (sel.value !== vehicleName && vehicleName) sel.value = vehicleName;
        }
        const pb = primary?.querySelector("button");
        if (pb) { pb.textContent = plugText; pb.setAttribute("onclick", `evseAction('${e.evse_id}', '${plugAction}')`); }
        const advEl = card.querySelector("details.evse-advanced");
        if (advEl) {
          advEl.querySelector("summary").innerHTML = advSummary;
          advEl.querySelector(".evse-actions").innerHTML = advActions;
        }
        return "";
      }
      return `
        <div class="evse-card ${e.status || "idle"}" data-evse="${e.evse_id}">
          <div class="evse-header">${headerHtml}</div>
          <div class="evse-metrics">${metricsHtml}</div>
          <div class="evse-soc-wrap">${socHtml}</div>
          <div class="evse-actions-primary">${presetSelect}${plugBtn}<button onclick="inspectOCPP('${e.evse_id}')">OCPP 1.6</button><button onclick="openOcppConsole('${e.evse_id}')">2.0.1</button></div>
          <details class="evse-advanced" data-evse="${e.evse_id}"${window._openEvseAdvanced.has(e.evse_id) ? " open" : ""} ontoggle="window._openEvseAdvanced && window._openEvseAdvanced[this.open ? 'add' : 'delete']('${e.evse_id}')"><summary>${advSummary}</summary><div class="evse-actions">${advActions}</div></details>
        </div>
      `;
    });
  if (!canPatch) evseGrid.innerHTML = cardsHtml.join("");

  // Alerts
  const alertList = document.getElementById("alert-list");
  const filter = window._alertFilter || "all";
  const filteredAlerts = filter === "all" ? snap.alerts : snap.alerts.filter((a) => a.severity === filter);
  if (filteredAlerts.length > 0) {
    alertList.innerHTML = filteredAlerts.map((a) => {
      const aIdx = snap.alerts.indexOf(a);
      const badge = a.source === "ai-agent" ? `<span class="ai-healed-pill">✨ ${isTr ? "AI Çözdü" : "AI Auto-Healed"}</span>`
        : (a.severity === "warning" || a.severity === "critical") ? `<button type="button" class="badge action-btn ai-solve-btn" onclick="diagnoseWithAi('alert', ${aIdx})">✨ ${isTr ? "AI Çöz" : "AI Solve"}</button>` : "";
      return `<li class="alert-item ${a.severity}"><div class="alert-meta-row"><span class="alert-meta">${new Date(a.timestamp).toLocaleTimeString()} · ${a.source}</span>${badge}</div>${a.message}</li>`;
    }).join("");
  } else {
    alertList.innerHTML = `<li class="alert-item info">${typeof t === "function" ? t("no_alerts") : "No alerts matching filter"} (${filter}).</li>`;
  }
}

const postJSON = (url, data) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
const injectFault = (evseId, active) => fetch(`/api/evse/${evseId}/fault?active=${active}`, { method: "POST" });
const toggleAutoBess = () => fetch(`/api/bess/auto?enabled=${!Boolean(window._autoBessEnabled)}`, { method: "POST" });
const toggleAutoThermal = () => fetch(`/api/derating/auto?enabled=${!Boolean(window._autoThermalEnabled)}`, { method: "POST" });
const toggleTargetSoC = (evseId, targetSoc) => postJSON(`/api/evse/${evseId}/action`, { action: "set_schedule", target_soc_pct: targetSoc });
const autoBalancePhases = () => fetch("/api/phases/auto-balance", { method: "POST" });
const setDerating = (temp) => postJSON("/api/derating", { transformer_temp_c: Number(temp) });
const setSolar = (amps) => postJSON("/api/solar", { solar_generation_a: Number(amps) });
const setBess = (amps) => postJSON("/api/bess", { bess_discharge_a: Number(amps) });

function connectWS() {
  if (window.IS_STATIC_PAGES && typeof window.startBrowserDemo === "function") {
    window.startBrowserDemo();
    return;
  }
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const savedKey = localStorage.getItem("gridbalance-api-key") || localStorage.getItem("gridbalance-token");
  const wsQuery = savedKey ? `?token=${encodeURIComponent(savedKey)}` : "";
  const ws = new WebSocket(`${proto}://${location.host}/ws${wsQuery}`);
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
  else if (ev.key === "4") document.getElementById("nav-ai-tab")?.click();
  else if (ev.key.toLowerCase() === "a" && typeof window.toggleAiFab === "function") window.toggleAiFab();
  else if (ev.key.toLowerCase() === "t") document.getElementById("btn-jury-tour")?.click();
  else if (ev.key.toLowerCase() === "p") window.print();
});
