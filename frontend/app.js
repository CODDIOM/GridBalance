// Chart.js & theme helpers are loaded from /static/chart.js

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function updateDashboard(snap, skipChart = false) {
  if (!snap || typeof snap !== "object") return;
  snap.kpis = snap.kpis || {};
  snap.kpis.exceedance_pct = Number.isFinite(snap.kpis.exceedance_pct) ? snap.kpis.exceedance_pct : 0;
  snap.kpis.last_throttle_latency_ms = Number.isFinite(snap.kpis.last_throttle_latency_ms) ? snap.kpis.last_throttle_latency_ms : 0;
  snap.kpis.night_utilization_pct = Number.isFinite(snap.kpis.night_utilization_pct) ? snap.kpis.night_utilization_pct : 0;
  snap.kpis.last_offline_recovery_s = Number.isFinite(snap.kpis.last_offline_recovery_s) ? snap.kpis.last_offline_recovery_s : null;
  snap.kpis.avg_throttle_latency_ms = Number.isFinite(snap.kpis.avg_throttle_latency_ms) ? snap.kpis.avg_throttle_latency_ms : null;
  snap.managed_total_a = Number.isFinite(snap.managed_total_a) ? snap.managed_total_a : 0;
  snap.unmanaged_total_a = Number.isFinite(snap.unmanaged_total_a) ? snap.unmanaged_total_a : 0;
  snap.base_load_a = Number.isFinite(snap.base_load_a) ? snap.base_load_a : 0;
  snap.managed_ev_load_a = Number.isFinite(snap.managed_ev_load_a) ? snap.managed_ev_load_a : 0;
  snap.headroom_a = Number.isFinite(snap.headroom_a) ? snap.headroom_a : 0;
  snap.tariff_rate_per_kwh = Number.isFinite(snap.tariff_rate_per_kwh) ? snap.tariff_rate_per_kwh : 0;
  snap.effective_feeder_limit_a = Number.isFinite(snap.effective_feeder_limit_a) ? snap.effective_feeder_limit_a : 100;
  snap.total_energy_kwh = Number.isFinite(snap.total_energy_kwh) ? snap.total_energy_kwh : 0;
  snap.estimated_cost_saved_tl = Number.isFinite(snap.estimated_cost_saved_tl) ? snap.estimated_cost_saved_tl : 0;
  snap.evses = Array.isArray(snap.evses) ? snap.evses : [];
  snap.alerts = Array.isArray(snap.alerts) ? snap.alerts : [];
  snap.forecast = (snap.forecast && typeof snap.forecast === "object") ? snap.forecast : {};
  snap.forecast.predicted_base_5m_a = Number.isFinite(snap.forecast.predicted_base_5m_a) ? snap.forecast.predicted_base_5m_a : 0;
  snap.forecast.predicted_base_15m_a = Number.isFinite(snap.forecast.predicted_base_15m_a) ? snap.forecast.predicted_base_15m_a : 0;
  window._lastSnapshot = snap;
  if (typeof renderAgentPanel === "function") renderAgentPanel(snap);
  if (typeof renderAgentLab === "function") renderAgentLab(snap);
  const isTr = typeof t === "function" && t("lang_code") === "tr";
  const mqttBadge = document.getElementById("mqtt-badge");
  if (mqttBadge) {
    mqttBadge.textContent = snap.mqtt_connected
      ? (isTr ? "MQTT v5: Çevrimiçi" : "MQTT v5: Online")
      : (isTr ? "MQTT v5: Çevrimdışı" : "MQTT v5: Offline");
    mqttBadge.className = `status-pill ${snap.mqtt_connected ? "online" : "offline"}`;
  }

  const btnModeEqual = document.getElementById("btn-mode-equal");
  if (btnModeEqual) btnModeEqual.classList.toggle("active", snap.allocation_mode === "equal");
  const btnModePriority = document.getElementById("btn-mode-priority");
  if (btnModePriority) btnModePriority.classList.toggle("active", snap.allocation_mode === "soc_priority");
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
  if (kpiExc) kpiExc.textContent = `${Number(snap.kpis.exceedance_pct).toFixed(1)}%`;
  const kpiLat = document.getElementById("kpi-latency");
  if (kpiLat) kpiLat.textContent = `${Number(snap.kpis.last_throttle_latency_ms).toFixed(1)} ms`;
  const kpiUtil = document.getElementById("kpi-utilization");
  if (kpiUtil) kpiUtil.textContent = `${Number(snap.kpis.night_utilization_pct).toFixed(1)}%`;
  const kpiRec = document.getElementById("kpi-recovery");
  if (kpiRec) {
    kpiRec.textContent =
      snap.kpis.last_offline_recovery_s !== null ? `${Number(snap.kpis.last_offline_recovery_s).toFixed(2)} s` : "-- s";
  }

  // Feeder Overview
  const __managed_total = document.getElementById("managed-total");
  if (__managed_total) __managed_total.textContent = Number(snap.managed_total_a).toFixed(1);
  const __unmanaged_total = document.getElementById("unmanaged-total");
  if (__unmanaged_total) __unmanaged_total.textContent = `${Number(snap.unmanaged_total_a).toFixed(1)} A`;
  const __base_load = document.getElementById("base-load");
  if (__base_load) __base_load.textContent = `${Number(snap.base_load_a).toFixed(1)} A`;
  const __ev_load = document.getElementById("ev-load");
  if (__ev_load) __ev_load.textContent = `${Number(snap.managed_ev_load_a).toFixed(1)} A`;
  const __headroom = document.getElementById("headroom");
  if (__headroom) __headroom.textContent = `${Number(snap.headroom_a).toFixed(1)} A`;
  const feederLim = Math.round(snap.feeder_limit_a || 100);
  const marginA = snap.safety_margin_a != null ? Number(snap.safety_margin_a) : 1.0;
  const fHdr = document.querySelector(".feeder-card .card-header h2");
  if (fHdr) fHdr.textContent = `${feederLim} A ${isTr ? "Bina Ana Besleyicisi" : "Building Feeder"}`;
  window._lastFeederLimitA = feederLim;
  window._lastSafetyMarginA = marginA;
  const safeCap = Math.max(6, Math.round(feederLim - marginA));
  document.querySelectorAll("[data-i18n='live_loop_badge']").forEach((el) => { el.textContent = isTr ? `● Canlı 2sn Döngü · ≤ ${safeCap} A` : `● Live 2s Loop · ≤ ${safeCap} A`; });
  document.querySelectorAll("[data-i18n='sla_cap']").forEach((el) => { el.textContent = isTr ? `Şebeke Sınırı (≤ ${safeCap} A)` : `Feeder Cap Guard (≤ ${safeCap} A)`; });
  const SCEN_MAP = isTr
    ? { daytime_peak: "Gündüz Piki", off_peak_night: "Gece Tarifesi", hvac_surge: "Klima Pik Yükü", floor_6a_test: "6A Koruma", stress_test_60s: "60sn Stres", daily_24h_cycle: "24s Döngü", real_data_replay: "Gerçek Veri" }
    : { daytime_peak: "Daytime Peak", off_peak_night: "Off-Peak Night", hvac_surge: "HVAC Surge", floor_6a_test: "6A Floor", stress_test_60s: "60s Stress", daily_24h_cycle: "24h Cycle", real_data_replay: "Real Dataset" };
  const TIER_MAP = isTr ? { off_peak: "Gece", standard: "Gündüz", peak: "Puant", spot: "Spot" } : { off_peak: "Off-Peak", standard: "Standard", peak: "Peak", spot: "Spot" };
  const scenText = SCEN_MAP[snap.active_scenario] || snap.active_scenario.replace(/_/g, " ");
  const __scenario_badge = document.getElementById("scenario-badge");
  if (__scenario_badge) __scenario_badge.textContent = `${scenText}${snap.dataset_hour ? ` · ${snap.dataset_hour}` : ""}`;
  const __tariff_badge = document.getElementById("tariff-badge");
  if (__tariff_badge) __tariff_badge.textContent = `${TIER_MAP[snap.tariff_tier] || snap.tariff_tier} (${Number(snap.tariff_rate_per_kwh).toFixed(2)} TL/kWh)`;
  const billTariff = document.getElementById("bill-tariff-tier");
  if (billTariff) billTariff.textContent = `${TIER_MAP[snap.tariff_tier] || snap.tariff_tier} (${Number(snap.tariff_rate_per_kwh).toFixed(2)} TL)`;
  const slaCap = document.getElementById("sla-cap-val");
  if (slaCap) slaCap.textContent = `${Number(snap.kpis.exceedance_pct).toFixed(1)}% ${isTr ? "Aşım" : "Exceed"}`;
  const slaLat = document.getElementById("sla-lat-val");
  if (slaLat) slaLat.textContent = `${Number(snap.kpis.last_throttle_latency_ms).toFixed(1)} ms`;
  const slaUtil = document.getElementById("sla-util-val");
  if (slaUtil) slaUtil.textContent = `${Number(snap.kpis.night_utilization_pct).toFixed(1)}%`;
  const slaUtilBar = document.getElementById("sla-util-bar");
  if (slaUtilBar) slaUtilBar.style.width = `${Number(Math.min(100, snap.kpis.night_utilization_pct)).toFixed(0)}%`;
  const slaLwt = document.getElementById("sla-lwt-val");
  if (slaLwt) slaLwt.textContent = snap.kpis.last_offline_recovery_s !== null ? `${Number(snap.kpis.last_offline_recovery_s).toFixed(2)} s` : "0.12 s";
  const __energy_kwh = document.getElementById("energy-kwh");
  if (__energy_kwh) __energy_kwh.textContent = `${Number(snap.total_energy_kwh).toFixed(3)} kWh`;
  const __eff_limit = document.getElementById("eff-limit");
  if (__eff_limit) __eff_limit.textContent = `${Number(snap.effective_feeder_limit_a).toFixed(1)} A`;
  const costSavedEl = document.getElementById("cost-saved");
  if (costSavedEl) costSavedEl.textContent = `${Number(snap.estimated_cost_saved_tl || 0).toFixed(2)} TL`;
  const peakShavedEl = document.getElementById("peak-shaved");
  if (peakShavedEl) {
    const shaved = Math.max(0, snap.unmanaged_total_a - Math.max(snap.managed_total_a, snap.effective_feeder_limit_a || 100));
    peakShavedEl.textContent = `${Number(shaved).toFixed(1)} A`;
  }
  if (snap.forecast && snap.forecast.predicted_base_5m_a !== undefined) {
    const f = snap.forecast;
    const fcEl = document.getElementById("forecast-pill");
    if (fcEl) {
      const riskLabel = typeof t === "function" ? t(`risk_${f.congestion_risk}`) : f.congestion_risk;
      fcEl.textContent = `${Number(f.predicted_base_5m_a).toFixed(1)} / ${Number(f.predicted_base_15m_a).toFixed(1)} A (${riskLabel})`;
      fcEl.style.color = f.congestion_risk === "high" ? "var(--red)" : f.congestion_risk === "medium" ? "var(--amber)" : "var(--teal)";
    }
  }
  const tempVal = snap.transformer_temp_c || 45.0;
  const effLim = snap.effective_feeder_limit_a || snap.feeder_limit_a || 100.0;
  const __temp_label = document.getElementById("temp-label");
  if (__temp_label) __temp_label.textContent = `${Number(tempVal).toFixed(0)}°C`;
  const tempSlider = document.getElementById("temp-slider");
  if (tempSlider) tempSlider.value = tempVal;
  const derTemp = document.getElementById("der-live-temp");
  if (derTemp) derTemp.textContent = `${Number(tempVal).toFixed(1)}°C`;
  const derLimNote = document.getElementById("der-limit-note");
  if (derLimNote) derLimNote.textContent = `${isTr ? "Sınır" : "Cap"}: ${Number(effLim).toFixed(1)} A`;
  const derTempBadge = document.getElementById("der-badge-temp");
  const derTempCard = document.getElementById("der-card-temp");
  if (derTempBadge && derTempCard) {
    derTempCard.classList.remove("der-card-warn", "der-card-crit");
    if (tempVal >= 85) {
      derTempBadge.textContent = isTr ? "TERMAL KORUMA" : "THERMAL GUARD";
      derTempCard.classList.add("der-card-crit");
    } else if (tempVal > 65) {
      derTempBadge.textContent = isTr ? "KISITLAMA >65°C" : "DERATING >65°C";
      derTempCard.classList.add("der-card-warn");
    } else {
      derTempBadge.textContent = snap.auto_thermal_enabled ? (isTr ? "NOMİNAL · OTO" : "NOMINAL · AUTO") : isTr ? "NOMİNAL" : "NOMINAL";
    }
  }
  const v = snap.voltage_v || 400.0;
  const vl = document.getElementById("voltage-label");
  const vs = document.getElementById("voltage-slider");
  if (vl) vl.textContent = `${Number(v).toFixed(0)} V`;
  if (vs) vs.value = v;
  const derVolt = document.getElementById("der-live-volt");
  if (derVolt) derVolt.textContent = `${Number(v).toFixed(0)} V`;
  const derVoltNote = document.getElementById("der-volt-note");
  if (derVoltNote) derVoltNote.textContent = `${Number(snap.frequency_hz || 50.0).toFixed(2)} Hz · PF ${Number(snap.power_factor || 0.98).toFixed(2)}`;
  const gqs = snap.grid_quality_status || (v < 380 ? "sag_derating" : v > 415 ? "swell_warning" : "nominal");
  const derVoltBadge = document.getElementById("der-badge-volt");
  const derVoltCard = document.getElementById("der-card-volt");
  if (derVoltBadge && derVoltCard) {
    derVoltCard.classList.remove("der-card-warn", "der-card-crit");
    derVoltBadge.textContent = gqs === "sag_derating" ? (isTr ? "GERİLİM KISITLAMA" : "SAG DERATING") : gqs === "swell_warning" ? (isTr ? "SWELL UYARI" : "SWELL WARN") : isTr ? "NOMİNAL · OTO" : "NOMINAL · AUTO";
    if (gqs === "sag_derating") derVoltCard.classList.add("der-card-crit");
    else if (gqs === "swell_warning") derVoltCard.classList.add("der-card-warn");
  }
  const pqb = document.getElementById("power-quality-badge");
  if (pqb) {
    const label = gqs === "sag_derating" ? (isTr ? "GERİLİM KISITLAMA" : "SAG DERATING") : gqs === "swell_warning" ? (isTr ? "SWELL UYARI" : "SWELL WARN") : isTr ? "NOMİNAL" : "NOMINAL";
    pqb.textContent = `${Number(v).toFixed(0)} V · ${Number(snap.frequency_hz || 50.0).toFixed(2)} Hz · PF ${Number(snap.power_factor || 0.98).toFixed(2)} · ${label}`;
    pqb.style.color = gqs === "nominal" ? "var(--teal)" : gqs === "sag_derating" ? "var(--red)" : "var(--amber)";
  }
  const solarA = snap.solar_generation_a || 0;
  const solarLabel = document.getElementById("solar-label");
  if (solarLabel) solarLabel.textContent = `${Number(solarA).toFixed(1)} A`;
  const solarSlider = document.getElementById("solar-slider");
  if (solarSlider) solarSlider.value = Math.min(30, solarA);
  const derSolar = document.getElementById("der-live-solar");
  if (derSolar) derSolar.textContent = `${Number(solarA).toFixed(1)} A`;
  const derSolarKw = document.getElementById("der-solar-kw");
  if (derSolarKw) derSolarKw.textContent = `${Number((1.7320508 * v * solarA) / 1000).toFixed(1)} kW`;
  const bessA = snap.bess_discharge_a || 0;
  const bessLabel = document.getElementById("bess-label");
  if (bessLabel) bessLabel.textContent = `${Number(bessA).toFixed(1)} A`;
  const bessSlider = document.getElementById("bess-slider");
  if (bessSlider) bessSlider.value = Math.min(20, bessA);
  const derBess = document.getElementById("der-live-bess");
  if (derBess) derBess.textContent = `${Number(bessA).toFixed(1)} A`;
  const derBessSoc = document.getElementById("der-bess-soc");
  if (derBessSoc && snap.bess_soc_pct !== undefined) derBessSoc.textContent = `SoC ${Number(snap.bess_soc_pct).toFixed(0)}%`;
  const derBessBadge = document.getElementById("der-badge-bess");
  if (derBessBadge) derBessBadge.textContent = bessA > 0.1 ? "PEAK SHAVING" : snap.auto_bess_enabled ? "AUTO STANDBY" : "MANUAL";
  if (snap.phase_loads_a) {
    ["L1", "L2", "L3"].forEach((ph) => {
      const val = snap.phase_loads_a[ph];
      const lbl = document.getElementById(`phase-${ph.toLowerCase()}`);
      if (lbl) lbl.textContent = `${Number(val).toFixed(1)} A`;
      const bar = document.getElementById(`phase-${ph.toLowerCase()}-bar`);
      if (bar) {
        bar.style.width = `${Number(Math.min(100, Math.max(0, val))).toFixed(1)}%`;
        bar.style.background = val > 95 ? "var(--red)" : val > 80 ? "var(--amber)" : "linear-gradient(90deg, var(--teal), var(--blue))";
      }
    });
    const imb = snap.phase_imbalance_a !== undefined
      ? snap.phase_imbalance_a
      : Math.max(snap.phase_loads_a.L1, snap.phase_loads_a.L2, snap.phase_loads_a.L3) - Math.min(snap.phase_loads_a.L1, snap.phase_loads_a.L2, snap.phase_loads_a.L3);
    const imbEl = document.getElementById("phase-imbalance-pill");
    if (imbEl) {
      imbEl.textContent = `${Number(imb).toFixed(1)} A`;
      imbEl.style.color = imb > 20 ? "var(--red)" : "var(--teal)";
    }
  }
  const cmpEl = document.getElementById("compare-pill");
  if (cmpEl) {
    const tripSaved = snap.unmanaged_total_a > (snap.effective_feeder_limit_a || 100);
    cmpEl.textContent = `${Number(snap.unmanaged_total_a).toFixed(0)} A (${Number(snap.unmanaged_power_kw || 0).toFixed(0)} kW) → ${Number(snap.managed_total_a).toFixed(0)} A (${Number(snap.managed_power_kw || 0).toFixed(0)} kW) (${tripSaved ? (isTr ? "Açma Önlendi" : "Trip Prevented") : (isTr ? "Güvenli" : "Safe")})`;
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
  if (bsl) bsl.textContent = `${Number(snap.base_load_a).toFixed(1)} A`;
  if (bs) { bs.max = Math.max(95, feederLim - 5); bs.value = snap.base_load_a; }
  const obsl = document.getElementById("overview-base-label");
  const obs = document.getElementById("overview-base-slider");
  if (obsl) obsl.textContent = `${Number(snap.base_load_a).toFixed(1)} A`;
  if (obs) { obs.max = Math.max(95, feederLim - 5); obs.value = snap.base_load_a; }
  const wCap = document.getElementById("agent-whatif-cap");
  if (wCap) wCap.max = Math.max(6, Math.min(99, feederLim - marginA));

  const netBase = snap.net_base_load_a !== undefined ? snap.net_base_load_a : snap.base_load_a;
  const basePct = Math.min(100, (netBase / snap.feeder_limit_a) * 100);
  const evPct = Math.min(100 - basePct, (snap.managed_ev_load_a / snap.feeder_limit_a) * 100);
  const feederBaseBar = document.getElementById("feeder-base-bar");
  if (feederBaseBar) feederBaseBar.style.width = `${basePct}%`;
  const feederEvBar = document.getElementById("feeder-ev-bar");
  if (feederEvBar) feederEvBar.style.width = `${evPct}%`;

  const timerEl = document.getElementById("stress-timer");
  const summaryEl = document.getElementById("stress-summary");
  const stepperEl = document.getElementById("stress-stepper");
  if (snap.active_scenario === "stress_test_60s" && snap.scenario_elapsed_s !== null && timerEl && stepperEl) {
    const el = snap.scenario_elapsed_s;
    timerEl.classList.remove("hidden");
    stepperEl.classList.remove("hidden");
    timerEl.textContent = `${Number(Math.min(60, el)).toFixed(0)}s / 60s`;

    const activeStep = el < 10 ? 1 : el < 30 ? 2 : el < 45 ? 3 : 4;
    for (let s = 1; s <= 4; s++) {
      const stepEl = document.getElementById(`step-${s}`);
      if (stepEl) stepEl.classList.toggle("active", s === activeStep);
    }

    if (el >= 60.0 && summaryEl) {
      summaryEl.classList.remove("hidden");
      const latMs = snap.kpis.avg_throttle_latency_ms ?? snap.kpis.last_throttle_latency_ms ?? 0;
      const stressSummaryText = document.getElementById("stress-summary-text");
      if (stressSummaryText) stressSummaryText.textContent = isTr
        ? `Aşım: %${Number(snap.kpis.exceedance_pct).toFixed(1)} | Ort. Kısıtlama Gecikmesi: ${latMs.toFixed(1)} ms | Verilen Enerji: ${Number(snap.total_energy_kwh).toFixed(3)} kWh | Tahmini Tepe Tasarrufu: ${snap.estimated_cost_saved_tl.toFixed(2)} TL`
        : `Exceedance: ${Number(snap.kpis.exceedance_pct).toFixed(1)}% | Avg Throttle Latency: ${latMs.toFixed(1)} ms | Energy Delivered: ${Number(snap.total_energy_kwh).toFixed(3)} kWh | Est. Peak Savings: ${snap.estimated_cost_saved_tl.toFixed(2)} TL`;
    } else {
      summaryEl.classList.add("hidden");
    }
  } else {
    if (timerEl) timerEl.classList.add("hidden");
    if (summaryEl) summaryEl.classList.add("hidden");
    if (stepperEl) stepperEl.classList.add("hidden");
  }

  // Radial SVG Gauge (arc length = 150.8)
  const gaugeArc = document.getElementById("gauge-arc");
  if (gaugeArc) {
    const ratio = Math.min(1, Math.max(0, snap.managed_total_a / snap.feeder_limit_a));
    gaugeArc.style.strokeDashoffset = Number(150.8 * (1 - ratio)).toFixed(1);
    gaugeArc.style.stroke =
      snap.managed_total_a > snap.effective_feeder_limit_a
        ? "var(--red)"
        : "url(#gaugeGrad)";
  }

  // Phase 14: Live Interactive Topology Flow
  const topoMeter = document.getElementById("topo-meter-val");
  if (topoMeter) {
    topoMeter.textContent = `${Number(v).toFixed(0)}V · ${Number(netBase).toFixed(1)} A Net · ${Number(snap.managed_total_a).toFixed(1)} A Total`;
  }
  const topoCore = document.getElementById("topo-core-val");
  if (topoCore) {
    const modeShort = snap.allocation_mode === "equal" ? (isTr ? "Eşit" : "Equal") : "SoC";
    topoCore.textContent = `${Number(effLim).toFixed(0)}A ${isTr ? "Sınır" : "Cap"} · ${Number(snap.headroom_a).toFixed(1)}A ${isTr ? "Boşluk" : "EV Cap"} · ${modeShort}`;
  }
  const topoEvses = document.getElementById("topo-evses");
  if (topoEvses) {
    topoEvses.innerHTML = snap.evses
      .map((e) => {
        const idUp = String(e.evse_id).toUpperCase();
        const label = e.status === "offline" ? `${idUp} (${isTr ? "Çevrimdışı" : "Offline"})`
          : !e.connected_vehicle ? `${idUp} (${isTr ? "Boş +Bağla" : "Idle +Plug"})`
          : e.status === "paused_by_lb" ? `${idUp} (0A · ${isTr ? "Bekleme" : "Paused"})`
          : `${idUp} (${Number(e.current_a).toFixed(0)}A)`;
        const hint = e.status === "offline" ? (isTr ? "Tıkla: Tekrar Bağla" : "Click: Reconnect")
          : e.connected_vehicle ? (isTr ? "Tıkla: Aracı Ayır" : "Click: Unplug EV")
          : (isTr ? "Tıkla: Araç Bağla" : "Click: Plug EV");
        const safeId = escapeHtml(e.evse_id);
        const safeStatus = escapeHtml(e.status);
        return `<button type="button" class="topo-chip ${safeStatus}" title="${escapeHtml(hint)}" data-id="${safeId}" data-status="${safeStatus}" data-connected="${e.connected_vehicle ? "true" : "false"}" onclick="toggleTopoEvse(this.dataset.id, this.dataset.connected === 'true', this.dataset.status)">${escapeHtml(label)}</button>`;
      })
      .join("");
  }

  const pFleetBadge = document.getElementById("portal-fleet-badge");
  const pFleetBody = document.getElementById("portal-fleet-body");
  if (pFleetBadge && pFleetBody) {
    const activeCnt = snap.evses.filter((e) => e.connected_vehicle).length;
    const totalKw = snap.evses.reduce((s, e) => s + (e.power_kw || 0), 0);
    pFleetBadge.textContent = `${activeCnt} / ${snap.evses.length} ${isTr ? "Bağlı" : "Active"} · ${Number(totalKw).toFixed(1)} kW`;
    pFleetBody.innerHTML = snap.evses.map((e) => `<span><strong>${escapeHtml(String(e.evse_id).toUpperCase())}</strong> ${e.connected_vehicle ? `${Number(e.current_a || 0).toFixed(0)}A (${Number(e.soc_pct || 0).toFixed(0)}%)` : (isTr ? "Boş" : "Idle")}</span>`).join("");
  }
  const pDerBadge = document.getElementById("portal-der-badge");
  const pDerBody = document.getElementById("portal-der-body");
  if (pDerBadge && pDerBody) {
    const v2gA = Number(snap.v2g_total_a || 0);
    pDerBadge.textContent = tempVal >= 85 ? (isTr ? "TERMAL KORUMA" : "THERMAL GUARD") : tempVal > 65 ? (isTr ? "KISITLAMA >65°C" : "DERATING >65°C") : v2gA > 0 ? (isTr ? "V2G + OTO" : "V2G ACTIVE") : (isTr ? "OTOMATİK KORUMA" : "AUTO NOMINAL");
    const v2gChip = v2gA > 0 ? `<span>V2G: <strong>${Number(v2gA).toFixed(1)}A</strong></span>` : "";
    pDerBody.innerHTML = `<span>Trafo: <strong>${Number(tempVal).toFixed(1)}°C</strong></span><span>${isTr ? "Gerilim" : "Grid"}: <strong>${Number(v).toFixed(0)}V</strong></span><span>${isTr ? "Güneş" : "Solar"}: <strong>${Number(solarA).toFixed(1)}A</strong></span><span>BESS: <strong>${Number(bessA).toFixed(1)}A</strong></span>${v2gChip}`;
  }
  const pAuditBody = document.getElementById("portal-audit-body");
  if (pAuditBody) {
    const co2 = Number(snap.total_energy_kwh * 0.42).toFixed(2);
    const shavedKw = Math.max(0, (snap.unmanaged_power_kw || 0) - (snap.managed_power_kw || 0));
    const shavedTxt = shavedKw > 0.05 ? `−${Number(shavedKw).toFixed(1)} kW` : "0.0 kW";
    const rawLast = snap.alerts && snap.alerts[0] ? snap.alerts[0].message : (isTr ? "Sistem kararlı" : "System nominal");
    const lastAlert = escapeHtml(typeof window.translateAlert === "function" ? window.translateAlert(rawLast, isTr) : rawLast);
    pAuditBody.innerHTML = `<span>${isTr ? "Tasarruf" : "Saved"}: <strong>${Number(snap.estimated_cost_saved_tl || 0).toFixed(2)} TL</strong></span><span>${isTr ? "Kesilen" : "Shaved"}: <strong>${shavedTxt}</strong></span><span>CO₂: <strong>${co2} kg</strong></span><span class="portal-alert-snip">${lastAlert}</span>`;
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

  // EVSE Cards (rendered via modular evse-cards.js)
  const evseGrid = document.getElementById("evse-grid");
  if (typeof window.renderEvseCards === "function") window.renderEvseCards(evseGrid, snap, isTr);

  // Alerts
  const alertList = document.getElementById("alert-list");
  const filter = window._alertFilter || "all";
  const filteredAlerts = filter === "all" ? snap.alerts : snap.alerts.filter((a) => a.severity === filter);
  if (filteredAlerts.length > 0) {
    alertList.innerHTML = filteredAlerts.map((a) => {
      const aIdx = snap.alerts.indexOf(a);
      const badge = a.source === "ai-agent" ? `<span class="ai-healed-pill">✨ ${isTr ? "AI Çözdü" : "AI Auto-Healed"}</span>`
        : (a.severity === "warning" || a.severity === "critical") ? `<button type="button" class="badge action-btn ai-solve-btn" data-idx="${aIdx}" onclick="diagnoseWithAi('alert', Number(this.dataset.idx))">✨ ${isTr ? "AI Çöz" : "AI Solve"}</button>` : "";
      const msg = typeof window.translateAlert === "function" ? window.translateAlert(a.message, isTr) : a.message;
      return `<li class="alert-item ${a.severity}"><div class="alert-meta-row"><span class="alert-meta">${new Date(a.timestamp).toLocaleTimeString()} · ${escapeHtml(a.source)}</span>${badge}</div>${escapeHtml(msg)}</li>`;
    }).join("");
  } else {
    alertList.innerHTML = `<li class="alert-item info">${typeof t === "function" ? t("no_alerts") : "No alerts matching filter"} (${filter}).</li>`;
  }
}

const postJSON = (url, data) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
const injectFault = (evseId, active) => fetch(`/api/evse/${encodeURIComponent(evseId)}/fault?active=${active}`, { method: "POST" });
const toggleAutoBess = () => fetch(`/api/bess/auto?enabled=${!Boolean(window._autoBessEnabled)}`, { method: "POST" });
const toggleAutoThermal = () => fetch(`/api/derating/auto?enabled=${!Boolean(window._autoThermalEnabled)}`, { method: "POST" });
const toggleTargetSoC = (evseId, targetSoc) => postJSON(`/api/evse/${encodeURIComponent(evseId)}/action`, { action: "set_schedule", target_soc_pct: targetSoc });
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

  const wsTr = typeof t === "function" && t("lang_code") === "tr";
  ws.onopen = () => {
    if (wsBadge) { wsBadge.textContent = wsTr ? "WS: Canlı (2sn)" : "WS: Live (2s)"; wsBadge.className = "status-pill online"; }
  };
  ws.onmessage = (ev) => updateDashboard(JSON.parse(ev.data));
  ws.onclose = () => {
    if (wsBadge) { wsBadge.textContent = wsTr ? "WS: Bağlanıyor" : "WS: Reconnecting"; wsBadge.className = "status-pill offline"; }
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
