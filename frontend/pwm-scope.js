/**
 * Live IEC 61851-1 1 kHz PWM Oscilloscope + 3D Substation Digital Twin Modal + Grid Resilience Demo.
 */
(function () {
  let selectedBay = "evse-1";
  let resilienceRunning = false;

  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const lbl = (en, tr) => (isTr() ? tr : en);
  const esc = (v) =>
    String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function buildSquareWavePath(dutyPct) {
    const d = Math.max(0, Math.min(96, Number(dutyPct || 0)));
    const w = 360;
    const cycles = 3;
    const cw = w / cycles;
    const yHi = 18;
    const yLo = 76;
    const yZero = 47;
    if (d <= 0.1) return `M 0 ${yZero} L ${w} ${yZero}`;
    let path = `M 0 ${yLo}`;
    for (let i = 0; i < cycles; i++) {
      const x0 = i * cw;
      const xHi = x0 + (cw * d) / 100;
      const xEnd = (i + 1) * cw;
      path += ` L ${Number(x0).toFixed(1)} ${yHi} L ${Number(xHi).toFixed(1)} ${yHi} L ${Number(xHi).toFixed(1)} ${yLo} L ${Number(xEnd).toFixed(1)} ${yLo}`;
    }
    return path;
  }

  function renderPwmScope(snap) {
    const card = document.getElementById("pwm-scope-card");
    if (!card || !snap) return;
    const evses = snap.evses || [];
    const bay = evses.find((e) => e.evse_id === selectedBay) || evses[0];
    if (!bay) return;
    const cur = Number(bay.current_a || 0);
    const lim = Number(bay.allocated_limit_a || 0);
    const duty = cur >= 6 ? Math.min(96, Number((cur / 0.6).toFixed(1))) : 0;
    const cpState =
      bay.status === "offline"
        ? "F · FAULT"
        : bay.connected_vehicle && cur >= 6
        ? "C · CHARGING (+6V / -12V)"
        : bay.connected_vehicle
        ? "B · CONNECTED (+9V)"
        : "A · IDLE (+12V DC)";

    const wave = document.getElementById("pwm-wave-path");
    if (wave) {
      wave.setAttribute("d", buildSquareWavePath(duty));
      wave.setAttribute("stroke", bay.status === "offline" ? "#f87171" : duty > 0 ? "#2dd4bf" : "#94a3b8");
    }
    const volt = Number((window._lastSnapshot && window._lastSnapshot.voltage_v) || 400);
    const freq = Number((window._lastSnapshot && window._lastSnapshot.frequency_hz) || 50);
    const pf = Number((window._lastSnapshot && window._lastSnapshot.power_factor) || 0.98);
    const imb = Number((snap.phase_imbalance_a) || 0).toFixed(1);
    const tariff = String(snap.tariff_tier || "standard");
    const tariffRate = Number(snap.tariff_rate_per_kwh || 0).toFixed(2);
    const temp = Number(snap.transformer_temp_c || 45).toFixed(0);
    const safetyMargin = Number(snap.safety_margin_a || 1).toFixed(1);
    const managedKw = Number(snap.managed_power_kw || 0).toFixed(1);
    const headroomA = Math.max(0, Number(snap.effective_feeder_limit_a || snap.feeder_limit_a || 100) - Number(snap.managed_total_a || 0)).toFixed(1);
    const voltBadge = volt < 380 ? ` · <span style="color:#f87171;font-weight:700;">⚠ ${volt.toFixed(0)} V sag</span>` : volt > 415 ? ` · <span style="color:#fbbf24;font-weight:700;">⚠ ${volt.toFixed(0)} V swell</span>` : ` · ${volt.toFixed(0)} V`;
    const meta = document.getElementById("pwm-scope-meta");
    if (meta) {
      meta.innerHTML = `
        <span><strong>${esc(String(bay.evse_id).toUpperCase())}</strong> · ${cpState} · ${Number(bay.phases) === 1 ? esc(String(bay.assigned_phase || "L1")) + " 1P" : "3P"}</span>
        <span>${lbl("Duty Cycle", "Doluluk Oranı")}: <strong>${Number(duty).toFixed(1)}%</strong> (${Number(cur).toFixed(1)} A / ${Number(lim).toFixed(1)} A cap)</span>
        <span>ESP32 HIL: <strong>1.00 kHz</strong> · Watchdog <strong>6s OK</strong>${voltBadge}</span>
        <span>ƒ ${freq.toFixed(2)} Hz · PF ${pf.toFixed(2)}</span>
        <span>Imb ${imb} A · 🌡 ${temp}°C · Safety ${safetyMargin} A</span>
        <span>⚡ ${managedKw} kW · Headroom ${headroomA} A</span>
        <span>💰 ${tariff} (${tariffRate} TL/kWh)</span>`;
    }
    card.querySelectorAll(".pwm-bay-btn").forEach((b) => {
      const act = b.dataset.bay === bay.evse_id;
      b.style.background = act ? "var(--teal)" : "";
      b.style.color = act ? "#fff" : "";
    });
  }

  function renderTwinOverlay(snap) {
    const ov = document.getElementById("twin-live-overlay");
    if (!ov || !snap) return;
    const total = Number(snap.managed_total_a || 0).toFixed(1);
    const unmanagedKw = Number(snap.unmanaged_power_kw || 0).toFixed(1);
    const limit = Number(snap.effective_feeder_limit_a || snap.feeder_limit_a || 100).toFixed(0);
    const feederLimit = Number(snap.feeder_limit_a || 100).toFixed(0);
    const headroom = Math.max(0, Number(limit) - Number(total)).toFixed(1);
    const peakShaved = Math.max(0, Number(snap.unmanaged_total_a || 0) - Number(snap.managed_total_a || 0)).toFixed(1);
    const solar = Number(snap.solar_generation_a || 0).toFixed(1);
    const grossLoad = Math.max(0.1, Number(snap.base_load_a || 0) + Number(snap.managed_ev_load_a || 0));
    const solarShare = Math.min(100, (Number(snap.solar_generation_a || 0) / grossLoad) * 100).toFixed(1);
    const bess = Number(snap.bess_discharge_a || 0).toFixed(1);
    const bessSoc = Number(snap.bess_soc_pct || 80).toFixed(0);
    const v2g = Number(snap.v2g_total_a || 0).toFixed(1);
    const autoBess = Boolean(snap.auto_bess_enabled);
    const autoThermal = Boolean(snap.auto_thermal_enabled);
    const temp = Number(snap.transformer_temp_c || 45).toFixed(0);
    const freq = Number(snap.frequency_hz || 50).toFixed(2);
    const imb = Number(snap.phase_imbalance_a || 0).toFixed(1);
    const tariff = String(snap.tariff_tier || "standard");
    const tariffRate = Number(snap.tariff_rate_per_kwh || 0).toFixed(2);
    const energy = Number(snap.total_energy_kwh || 0).toFixed(2);
    const costSaved = Number(snap.estimated_cost_saved_tl || 0).toFixed(2);
    const co2Avoided = Number(snap.co2_avoided_kg || (snap.total_energy_kwh || 0) * 0.42).toFixed(2);
    const co2Trees = Number(snap.co2_avoided_trees_eq || ((snap.total_energy_kwh || 0) * 0.42) / 21.0).toFixed(1);
    const exceedPct = Number((snap.kpis && snap.kpis.exceedance_pct) || 0).toFixed(1);
    const throttleMs = Number((snap.kpis && snap.kpis.avg_throttle_latency_ms) || 0).toFixed(0);
    const lastRecov = (snap.kpis && snap.kpis.last_offline_recovery_s);
    const recovStr = lastRecov == null ? "n/a" : Number(lastRecov).toFixed(1) + "s";
    const congRisk = String((snap.forecast && snap.forecast.congestion_risk) || "low");
    const agentMode = String(snap.agent_mode || "shadow");
    const agentCap = snap.agent_cap_a == null ? "none" : Number(snap.agent_cap_a).toFixed(0) + "A";
    const agentApplyCount = Number(snap.agent_apply_count || 0);
    const agentInsightCount = (snap.agent_insights || []).length;
    const mqttOk = Boolean(snap.mqtt_connected);
    const predBase5m = Number((snap.forecast && snap.forecast.predicted_base_5m_a) || snap.base_load_a || 0).toFixed(1);
    const tempColor = Number(temp) >= 78 ? "#f87171" : Number(temp) >= 65 ? "#fbbf24" : "#5eead4";
    const faultedCount = (snap.evses || []).filter((e) => e && e.status === "offline").length;
    const evs = (snap.evses || []).map((e) => {
      const st = e.status === "offline" ? "#ef4444" : e.connected_vehicle ? "#14b8a6" : "#94a3b8";
      const val = e.status === "offline" ? "OFF" : e.connected_vehicle ? `${Number(e.current_a || 0).toFixed(1)} A` : "IDLE";
      return `<span style="display:inline-flex;align-items:center;gap:0.3rem;padding:0.2rem 0.5rem;border-radius:999px;background:rgba(15,23,42,0.86);color:#f8fafc;font-size:0.74rem;"><span style="width:7px;height:7px;border-radius:50%;background:${st};"></span>${esc(String(e.evse_id).toUpperCase())}: <strong>${val}</strong></span>`;
    });
    ov.innerHTML = `
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#5eead4;font-size:0.75rem;font-weight:600;">⚡ Feeder: ${total} / ${limit} A (limit ${feederLimit} A · unm ${unmanagedKw} kW)</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#fcd34d;font-size:0.75rem;">☀ Solar ${solar} A (${solarShare}%) · 🔋 BESS ${bess} A (SoC ${bessSoc}%)${Number(v2g) > 0 ? ` · ⚡ V2G ${v2g} A` : ""} · AutoBESS ${autoBess ? 'ON' : 'OFF'} · AutoThermal ${autoThermal ? 'ON' : 'OFF'}</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:${tempColor};font-size:0.75rem;">🌡 ${temp}°C · ƒ ${freq} Hz · Imb ${imb} A</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#fcd34d;font-size:0.75rem;">💰 ${tariff} (${tariffRate} TL/kWh)</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#5eead4;font-size:0.75rem;">🔋 ${energy} kWh · 💰 ${costSaved} TL · 🌱 ${co2Avoided} kg (${co2Trees} trees)</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#94a3b8;font-size:0.75rem;">KPIs exc ${exceedPct}% (n=${Number((snap.kpis && snap.kpis.exceedance_count) || 0)}) · thr ${throttleMs}ms (last ${Number((snap.kpis && snap.kpis.last_throttle_latency_ms) || 0).toFixed(0)}) · recov ${recovStr}</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:${congRisk === 'high' ? '#f87171' : congRisk === 'medium' ? '#fbbf24' : '#5eead4'};font-size:0.75rem;">Congestion: ${congRisk}</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#94a3b8;font-size:0.75rem;">Pred Base 5m: ${predBase5m} A</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#94a3b8;font-size:0.75rem;">Agent: ${agentMode} · cap ${agentCap} · applies ${agentApplyCount} · insights ${agentInsightCount}</span>${faultedCount ? `      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#f87171;font-size:0.75rem;">Faults: ${faultedCount}</span>` : ""}
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#5eead4;font-size:0.75rem;">Headroom ${headroom} A</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:#94a3b8;font-size:0.75rem;">Peak Shaved ${peakShaved} A</span>
      <span style="padding:0.22rem 0.55rem;border-radius:999px;background:rgba(15,23,42,0.88);color:${mqttOk ? '#22c55e' : '#f87171'};font-size:0.75rem;">MQTT ${mqttOk ? 'online' : 'offline'}</span>
      ${evs.join("")}`;
  }

  function openDigitalTwinModal() {
    if (typeof window.openInteractiveDigitalTwin === "function") {
      window.openInteractiveDigitalTwin();
      return;
    }
    const dlg = document.getElementById("digital-twin-modal");
    if (!dlg) return;
    const title = document.getElementById("digital-twin-title");
    if (title) title.textContent = lbl("3D Substation Digital Twin · Live Telemetry Model", "3B Trafo Dijital İkizi · Canlı Telemetri Modeli");
    renderTwinOverlay(window._lastSnapshot || {});
    if (!dlg.open) dlg.showModal();
  }

  async function runGridResilienceDemo() {
    if (resilienceRunning) return;
    resilienceRunning = true;
    const toast = (m) => typeof showActionToast === "function" && showActionToast(m);
    try {
      if (typeof setAgentMode === "function") await setAgentMode("auto");
      await fetch("/api/bess/auto?enabled=true", { method: "POST" });
      await fetch("/api/grid/voltage", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voltage_v: 368 }) });
      toast(lbl("⚡ Voltage Sag (368 V) — Auto-BESS + AI Feeder Guard active!", "⚡ Gerilim Düşümü (368 V) — Auto-BESS + AI Koruma devrede!"));
      if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
      setTimeout(async () => {
        try {
          await fetch("/api/grid/voltage", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voltage_v: 400 }) });
          toast(lbl("✅ Grid restored to 400 V — autonomous recovery complete.", "✅ Şebeke 400 V normale döndü — otonom toparlanma tamamlandı."));
          if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
        } finally {
          resilienceRunning = false;
        }
      }, 7500);
    } catch (_) {
      resilienceRunning = false;
    }
  }

  function injectVisualModels() {
    // 1. 3D Digital Twin button in Overview toolbar
    const actions = document.querySelector("#view-overview .chart-card .card-header .toolbar-actions");
    if (actions && !document.getElementById("btn-digital-twin")) {
      const btn = document.createElement("button");
      btn.id = "btn-digital-twin";
      btn.type = "button";
      btn.className = "badge action-btn";
      btn.textContent = lbl("🧊 3D Twin", "🧊 3B Model");
      btn.setAttribute("aria-label", lbl("Open 3D Substation Digital Twin", "3B Trafo Dijital İkizini Aç"));
      btn.addEventListener("click", openDigitalTwinModal);
      const ab = document.getElementById("btn-ab-compare");
      actions.insertBefore(btn, ab || actions.firstChild);
    }

    // 2. Grid Resilience Demo button in Chargers scenario bar
    const scenBar = document.querySelector("#tab-panel-scenarios .scenario-buttons");
    if (scenBar && !document.getElementById("btn-grid-resilience")) {
      const rBtn = document.createElement("button");
      rBtn.id = "btn-grid-resilience";
      rBtn.type = "button";
      rBtn.className = "badge action-btn";
      rBtn.textContent = lbl("🛡️ Grid Resilience", "🛡️ Şebeke Dayanıklılık");
      rBtn.addEventListener("click", runGridResilienceDemo);
      scenBar.appendChild(rBtn);
    }

    // 3. Live IEC 61851-1 1 kHz PWM Oscilloscope card in Chargers & Control
    const agentCard = document.getElementById("ai-agent-card");
    if (agentCard && !document.getElementById("pwm-scope-card")) {
      const sec = document.createElement("section");
      sec.id = "pwm-scope-card";
      sec.className = "card";
      sec.style.cssText = "margin-bottom:0.85rem;padding:0.8rem 1rem;border-top:2px solid rgba(13,148,136,0.45);";
      sec.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.55rem;">
          <strong style="font-size:0.9rem;">📡 <span id="pwm-scope-title">${lbl("IEC 61851-1 Control Pilot · Live 1 kHz PWM Oscilloscope (ESP32 HIL)", "IEC 61851-1 Control Pilot · Canlı 1 kHz PWM Osiloskop (ESP32 HIL)")}</span></strong>
          <div style="display:flex;gap:0.3rem;">
            ${["evse-1", "evse-2", "evse-3", "evse-4"].map((id) => `<button type="button" class="badge action-btn pwm-bay-btn" data-bay="${id}">${String(id).toUpperCase()}</button>`).join("")}
          </div>
        </div>
        <div style="display:grid;grid-template-columns:minmax(260px,1.5fr) 1fr;gap:0.75rem;align-items:center;">
          <div style="background:#0b1324;border-radius:10px;padding:0.5rem 0.75rem;border:1px solid rgba(45,212,191,0.25);">
            <svg viewBox="0 0 360 94" width="100%" height="84" aria-label="IEC 61851-1 1 kHz PWM Waveform">
              <line x1="0" y1="18" x2="360" y2="18" stroke="rgba(148,163,184,0.18)" stroke-dasharray="4 4"/>
              <line x1="0" y1="47" x2="360" y2="47" stroke="rgba(148,163,184,0.28)" stroke-dasharray="2 3"/>
              <line x1="0" y1="76" x2="360" y2="76" stroke="rgba(148,163,184,0.18)" stroke-dasharray="4 4"/>
              <path id="pwm-wave-path" d="M 0 47 L 360 47" fill="none" stroke="#2dd4bf" stroke-width="2.6" stroke-linejoin="round"/>
              <text x="6" y="14" fill="#64748b" font-size="9">+12V</text>
              <text x="6" y="88" fill="#64748b" font-size="9">-12V · 1 kHz (T = 1.0 ms)</text>
            </svg>
          </div>
          <div id="pwm-scope-meta" style="display:flex;flex-direction:column;gap:0.35rem;font-size:0.82rem;color:var(--text);"></div>
        </div>`;
      agentCard.parentNode.insertBefore(sec, agentCard);
      sec.querySelectorAll(".pwm-bay-btn").forEach((b) =>
        b.addEventListener("click", () => {
          selectedBay = b.dataset.bay;
          renderPwmScope(window._lastSnapshot);
        })
      );
    }

    // 4. 3D Digital Twin Dialog
    if (!document.getElementById("digital-twin-modal")) {
      const cssHref = document.querySelector('link[href*="styles.css"]')?.getAttribute("href") || "";
      const imgSrc = cssHref.startsWith("/static/") ? "/static/assets/substation-twin.jpg" : "./assets/substation-twin.jpg";
      const dlg = document.createElement("dialog");
      dlg.id = "digital-twin-modal";
      dlg.className = "ocpp-modal";
      dlg.style.maxWidth = "860px";
      dlg.innerHTML = `
        <div class="ocpp-modal-header">
          <strong id="digital-twin-title">3D Substation Digital Twin</strong>
          <button type="button" class="ocpp-close-btn" aria-label="Close" onclick="document.getElementById(&quot;digital-twin-modal&quot;).close()">&times;</button>
        </div>
        <div style="position:relative;border-radius:12px;overflow:hidden;border:1px solid var(--border);background:#f8fafc;">
          <img src="${imgSrc}" alt="GridBalance-IoT 3D Substation Digital Twin" style="width:100%;height:auto;display:block;max-height:520px;object-fit:cover;" />
          <div id="twin-live-overlay" style="position:absolute;left:0.65rem;right:0.65rem;bottom:0.65rem;display:flex;flex-wrap:wrap;gap:0.4rem;"></div>
        </div>`;
      document.body.appendChild(dlg);
    }
  }

  function syncLabels() {
    const b1 = document.getElementById("btn-digital-twin");
    if (b1) b1.textContent = lbl("🧊 3D Twin", "🧊 3B Model");
    const b2 = document.getElementById("btn-grid-resilience");
    if (b2) b2.textContent = lbl("🛡️ Grid Resilience", "🛡️ Şebeke Dayanıklılık");
    const tEl = document.getElementById("pwm-scope-title");
    if (tEl) tEl.textContent = lbl("IEC 61851-1 Control Pilot · Live 1 kHz PWM Oscilloscope (ESP32 HIL)", "IEC 61851-1 Control Pilot · Canlı 1 kHz PWM Osiloskop (ESP32 HIL)");
    renderPwmScope(window._lastSnapshot);
  }

  document.addEventListener("keydown", (ev) => {
    if (ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const tag = (ev.target && ev.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (ev.key === "t" || ev.key === "T") {
      if (typeof window.openDigitalTwinModal === "function") {
        window.openDigitalTwinModal();
        ev.preventDefault();
      }
    }
  });

  window.openDigitalTwinModal = openDigitalTwinModal;
  window.runGridResilienceDemo = runGridResilienceDemo;
  window.renderPwmScope = renderPwmScope;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", injectVisualModels);
  } else {
    injectVisualModels();
  }
  document.addEventListener("langchange", syncLabels);
  setInterval(() => {
    if (window._lastSnapshot) {
      renderPwmScope(window._lastSnapshot);
      const dlg = document.getElementById("digital-twin-modal");
      if (dlg && dlg.open) renderTwinOverlay(window._lastSnapshot);
    }
  }, 1500);
})();
