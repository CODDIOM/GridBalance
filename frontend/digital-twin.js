/**
 * Photorealistic Interactive 3D Substation Digital Twin (GridBalance-IoT).
 * - Uses generated 3D isometric substation stage (4 empty bays) + transparent 3D EV PNG renders.
 * - Patches DOM in-place so the vehicle <select> dropdown NEVER closes during live 2s updates.
 */
(function () {
  let selectedId = "evse-1";
  let lastPatchAt = 0;
  let twinAutoRefresh = true;

  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const lbl = (en, tr) => (isTr() ? tr : en);

  function assetBase() {
    const cssHref = document.querySelector('link[href*="styles.css"]')?.getAttribute("href") || "";
    return cssHref.startsWith("/static/") ? "/static/assets/" : "./assets/";
  }

  const CAR_SPRITES = {
    "Togg T10X": { file: "car-togg.png", filter: "none" },
    "Tesla Model 3": { file: "car-tesla-white.png", filter: "none" },
    "Tesla Model Y LR": { file: "car-tesla-red.png", filter: "none" },
    "Renault Zoe": { file: "car-zoe-blue.png", filter: "none" },
    "Renault Megane E-Tech": { file: "car-zoe-blue.png", filter: "hue-rotate(28deg) brightness(0.92)" },
    "BYD Atto 3": { file: "car-togg.png", filter: "saturate(0.18) brightness(1.12)" },
    "Hyundai Ioniq 5": { file: "car-zoe-blue.png", filter: "saturate(0.12) brightness(0.75)" },
    "Kia EV6": { file: "car-tesla-white.png", filter: "brightness(0.86) contrast(1.08)" },
    "Volvo EX30": { file: "car-togg.png", filter: "hue-rotate(-25deg) saturate(1.1)" },
  };

  // Exact % positions of the 4 empty parking bays on substation-empty.jpg (ordered back-to-front by z)
  const BAYS = [
    { id: "evse-1", left: 48.5, top: 69.5, z: 14 },
    { id: "evse-2", left: 56.8, top: 63.0, z: 13 },
    { id: "evse-3", left: 65.2, top: 56.5, z: 12 },
    { id: "evse-4", left: 73.5, top: 50.0, z: 11 },
  ];

  function injectTwinStyles() {
    if (document.getElementById("gb-twin-style")) return;
    const st = document.createElement("style");
    st.id = "gb-twin-style";
    st.textContent = `
      .twin-stage { position:relative; width:100%; aspect-ratio:16/9; border-radius:12px; overflow:hidden; border:1px solid var(--border); background:#f8fafc; user-select:none; }
      .twin-bg { width:100%; height:100%; object-fit:cover; display:block; pointer-events:none; }
      .twin-hud { position:absolute; top:12px; left:12px; z-index:30; display:flex; flex-wrap:wrap; gap:0.55rem; align-items:center; padding:0.38rem 0.72rem; border-radius:9px; background:rgba(15,23,42,0.88); color:#f8fafc; font-size:0.78rem; backdrop-filter:blur(6px); }
      .twin-hint { position:absolute; top:14px; right:14px; z-index:30; padding:0.25rem 0.6rem; border-radius:999px; background:rgba(255,255,255,0.88); color:#334155; font-size:0.74rem; font-weight:600; border:1px solid rgba(148,163,184,0.35); }
      .twin-bay-slot { position:absolute; width:14.2%; aspect-ratio:1.45/1; transform:translate(-50%,-50%); pointer-events:none; display:flex; align-items:center; justify-content:center; border-radius:12px; transition:filter .2s ease; }
      .twin-bay-slot:hover { filter:drop-shadow(0 0 10px rgba(20,184,166,0.55)); }
      .twin-bay-slot.selected .twin-bay-pill { border-color:#2dd4bf; box-shadow:0 0 0 2px rgba(45,212,191,0.35); }
      .twin-car-img { width:100%; height:auto; display:block; pointer-events:none; filter:drop-shadow(0 8px 10px rgba(15,23,42,0.28)); transition:opacity .32s ease, transform .32s cubic-bezier(.22,1,.36,1); }
      .twin-bay-slot.empty .twin-car-img { opacity:0; transform:translate(16px,12px) scale(0.88); }
      .twin-soc-bar { position:absolute; bottom:-6px; left:50%; transform:translateX(-50%); width:62%; height:4px; border-radius:2px; background:rgba(15,23,42,0.18); overflow:hidden; pointer-events:none; }
      .twin-soc-fill { height:100%; border-radius:2px; background:linear-gradient(90deg,#14b8a6,#2dd4bf); transition:width .35s ease; }
      .twin-soc-target { position:absolute; top:0; bottom:0; width:2px; background:rgba(251,191,36,0.95); transform:translateX(-50%); pointer-events:none; box-shadow:0 0 3px rgba(251,191,36,0.6); }
      .twin-bay-slot.empty .twin-soc-bar { opacity:0; }
      .twin-cable { position:absolute; bottom:14%; left:50%; width:3px; height:22%; transform:translateX(-50%); border-radius:2px; background:linear-gradient(180deg,#2dd4bf,rgba(45,212,191,0.15)); opacity:0; pointer-events:none; transition:opacity .25s ease; }
      .twin-bay-slot.charging .twin-cable { opacity:1; animation:twinCablePulse 0.9s ease-in-out infinite; }
      .twin-bay-slot.charging .twin-car-img { animation:twinCarBob 1.6s ease-in-out infinite; }
      @keyframes twinCarBob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
      .twin-bay-slot.selected { filter: drop-shadow(0 0 12px rgba(20,184,166,0.6)); }
      .twin-bay-slot.faulted { animation: twinFaultShake 0.45s ease-in-out 2; }
      @keyframes twinFaultShake { 0%,100% { transform: translate(-50%,-50%); } 25% { transform: translate(calc(-50% - 3px), -50%); } 75% { transform: translate(calc(-50% + 3px), -50%); } }
      @keyframes twinCablePulse { 0%,100% { opacity:0.35; } 50% { opacity:1; } }
      .twin-phase-badge { position:absolute; top:-38px; left:50%; transform:translateX(-50%); padding:0.06rem 0.38rem; border-radius:999px; background:rgba(15,23,42,0.86); color:#fcd34d; font-size:0.62rem; font-weight:700; pointer-events:none; white-space:nowrap; }
      .twin-empty-tag { position:absolute; padding:0.22rem 0.55rem; border-radius:999px; background:rgba(255,255,255,0.92); border:1.5px dashed #94a3b8; color:#475569; font-size:0.72rem; font-weight:600; pointer-events:auto; cursor:pointer; transition:opacity .22s ease; }
      .twin-bay-slot:not(.empty) .twin-empty-tag { opacity:0; pointer-events:none; }
      .twin-bay-pill { position:absolute; top:-22px; left:50%; transform:translateX(-50%); white-space:nowrap; padding:0.18rem 0.52rem; border-radius:999px; background:rgba(15,23,42,0.92); color:#5eead4; border:1.5px solid transparent; font-size:0.7rem; font-weight:700; pointer-events:auto; cursor:pointer; }
      .twin-bay-pill.idle { color:#cbd5e1; }
      .twin-bay-pill.fault { color:#fca5a5; border-color:#ef4444; }
      .twin-bay-model { position:absolute; bottom:-14px; left:50%; transform:translateX(-50%); white-space:nowrap; padding:0.08rem 0.42rem; border-radius:6px; background:rgba(255,255,255,0.92); color:#0f172a; font-size:0.67rem; font-weight:700; pointer-events:auto; cursor:pointer; box-shadow:0 1px 4px rgba(15,23,42,0.12); }
      .twin-bay-slot.empty .twin-bay-model { opacity:0; pointer-events:none; }
      .twin-ctrl-bar { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:0.55rem; margin-top:0.65rem; padding:0.65rem 0.8rem; border-radius:10px; background:#f8fafc; border:1px solid var(--border); font-size:0.82rem; }
      .twin-ctrl-group { display:flex; flex-wrap:wrap; align-items:center; gap:0.4rem; }
      .twin-pill-btn { padding:0.3rem 0.65rem; border-radius:7px; border:1px solid var(--border); background:#fff; color:var(--text); font-size:0.78rem; cursor:pointer; font-weight:500; }
      .twin-pill-btn.active { background:var(--teal); color:#fff; border-color:var(--teal); }
      .twin-pill-btn.danger { color:#b91c1c; border-color:rgba(239,68,68,0.45); }
      .twin-peak-overlay { position:absolute; inset:0; pointer-events:none; opacity:0; transition:opacity .25s ease; background:radial-gradient(ellipse at center, rgba(239,68,68,0.18) 0%, transparent 70%); }
      .twin-stage.peak .twin-peak-overlay { opacity:1; animation:twinPeakPulse 1.2s ease-in-out infinite; }
      @keyframes twinPeakPulse { 0%,100% { opacity:0.15; } 50% { opacity:0.45; } }
      .twin-flow { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; z-index:8; }
      .twin-flow line { stroke:rgba(148,163,184,0.25); stroke-width:0.45; stroke-linecap:round; stroke-dasharray:1.2 1.2; }
      .twin-flow line.active { stroke:url(#twin-flow-grad); stroke-width:0.7; stroke-dasharray:1.6 1.1; animation:twinFlowDash 1s linear infinite; filter:drop-shadow(0 0 0.4px rgba(45,212,191,0.8)); }
      .twin-flow circle { fill:#5eead4; opacity:0.75; }
      .twin-live-dot { display:inline-block; width:7px; height:7px; border-radius:50%; background:#22c55e; box-shadow:0 0 6px #22c55e; animation:twinLivePulse 1.4s ease-in-out infinite; margin-right:4px; vertical-align:middle; }
      @keyframes twinLivePulse { 0%,100% { opacity:1; transform:scale(1); } 50% { opacity:0.45; transform:scale(0.7); } }
      @keyframes twinFlowDash { to { stroke-dashoffset: -5.4; } }
      .twin-hud.warn strong { color:#fbbf24 !important; }
      .twin-hud.crit strong { color:#f87171 !important; }
      @media (max-width: 640px) {
        .twin-stage { aspect-ratio: 4/3; }
        .twin-hud { font-size:0.68rem; gap:0.35rem; padding:0.28rem 0.5rem; }
        .twin-hint { display:none; }
        .twin-bay-pill { font-size:0.6rem; top:-18px; }
        .twin-phase-badge { display:none; }
        .twin-ctrl-bar { font-size:0.74rem; padding:0.5rem 0.55rem; }
      }
      @media (prefers-reduced-motion: reduce) {
        .twin-bay-slot.charging .twin-cable { animation:none; opacity:1; }
        .twin-flow line.active { animation:none; }
        .twin-bay-slot.charging .twin-car-img { animation:none; }
        .twin-bay-slot.faulted { animation:none; }
        .twin-car-img { transition:none; }
      }
    `;
    document.head.appendChild(st);
  }

  function buildTwinDomOnce(dlg) {
    if (dlg.querySelector("#twin-stage")) return;
    const base = assetBase();
    const baysHtml = BAYS.map(
      (b) => `
      <div class="twin-bay-slot" data-twin-bay="${b.id}" style="left:${b.left}%;top:${b.top}%;z-index:${b.z};">
        <span class="twin-bay-pill" data-twin-pill="${b.id}">${String(b.id).toUpperCase()}</span>
        <img class="twin-car-img" data-twin-car="${b.id}" src="${base}car-togg.png" alt="${b.id} EV" />
        <span class="twin-cable" data-twin-cable="${b.id}"></span>
        <span class="twin-phase-badge" data-twin-phase="${b.id}"></span>
        <span class="twin-soc-bar" data-twin-soc="${b.id}"><span class="twin-soc-fill" data-twin-socfill="${b.id}" style="width:50%;"></span><span class="twin-soc-target" data-twin-soctarget="${b.id}"></span></span>
        <span class="twin-empty-tag" data-twin-empty="${b.id}">+ ${String(b.id).toUpperCase()}</span>
        <span class="twin-bay-model" data-twin-model="${b.id}"></span>
      </div>`
    ).join("");

    const modelOpts = Object.keys(CAR_SPRITES).map((m) => `<option value="${m}">${m}</option>`).join("");
    const capBtns = [null, 10, 16, 24, 32]
      .map((v) => `<button type="button" class="twin-pill-btn twin-cap-btn" data-cap="${v === null ? "" : v}">${v === null ? "Auto" : `${v} A`}</button>`)
      .join("");

    const bayTabs = BAYS.map((b) => `<button type="button" class="twin-pill-btn twin-bay-tab" data-select-bay="${b.id}">${String(b.id).toUpperCase()}</button>`).join("");
    dlg.innerHTML = `
      <div class="ocpp-modal-header">
        <strong id="digital-twin-title"></strong>
        <button type="button" class="ocpp-close-btn" aria-label="Close" onclick="document.getElementById(&quot;digital-twin-modal&quot;).close()">&times;</button>
      </div>
      <div id="twin-stage" class="twin-stage">
        <img class="twin-bg" src="${base}substation-empty.jpg" alt="3D EV Charging Substation" />
        <div id="twin-hud" class="twin-hud"></div>
        <div id="twin-hint" class="twin-hint"></div>
        <div id="twin-peak-overlay" class="twin-peak-overlay"></div>
        <svg id="twin-flow" class="twin-flow" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <defs><linearGradient id="twin-flow-grad" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#22d3ee"/><stop offset="100%" stop-color="#14b8a6"/></linearGradient></defs>
          <line id="twin-flow-evse-1" x1="29" y1="30" x2="48.5" y2="69.5" />
          <line id="twin-flow-evse-2" x1="29" y1="30" x2="56.8" y2="63.0" />
          <line id="twin-flow-evse-3" x1="29" y1="30" x2="65.2" y2="56.5" />
          <line id="twin-flow-evse-4" x1="29" y1="30" x2="73.5" y2="50.0" />
          <circle id="twin-flow-node" cx="29" cy="30" r="1.2" />
        </svg>
        ${baysHtml}
      </div>
      <div id="twin-bay-controls" class="twin-ctrl-bar">
        <div class="twin-ctrl-group">
          ${bayTabs}
          <button type="button" id="twin-plug-btn" class="twin-pill-btn"></button>
          <select id="twin-model-select" class="twin-pill-btn" aria-label="Change EV Model">${modelOpts}</select>
        </div>
        <div class="twin-ctrl-group">
          <span id="twin-cap-lbl" style="color:var(--muted);"></span>
          ${capBtns}
        </div>
        <div class="twin-ctrl-group" style="width:100%;padding-top:0.45rem;border-top:1px dashed var(--border);justify-content:space-between;">
          <div class="twin-ctrl-group">
            <span id="twin-scen-lbl" style="color:var(--muted);font-weight:600;"></span>
            <button type="button" id="twin-btn-solar" class="twin-pill-btn">☀ Solar +15 A</button>
            <button type="button" id="twin-btn-hvac" class="twin-pill-btn">⚡ HVAC 60 A</button>
            <button type="button" id="twin-btn-fault" class="twin-pill-btn danger">🛡️ Fault (Auto-Heal)</button>
          </div>
          <button type="button" id="twin-btn-reset" class="twin-pill-btn">↺ Reset</button>
          <button type="button" id="twin-btn-pause" class="twin-pill-btn">⏸ Pause</button>
        </div>
      </div>`;

    dlg.querySelectorAll("[data-twin-pill],[data-twin-empty],[data-twin-model],[data-select-bay]").forEach((el) => {
      el.addEventListener("click", () => {
        selectedId = el.getAttribute("data-twin-pill") || el.getAttribute("data-twin-empty") || el.getAttribute("data-twin-model") || el.getAttribute("data-select-bay");
        patchTwinScene(window._lastSnapshot);
      });
    });

    document.getElementById("twin-plug-btn")?.addEventListener("click", async () => {
      const ev = ((window._lastSnapshot && window._lastSnapshot.evses) || []).find((x) => x.evse_id === selectedId);
      if (!ev || typeof evseAction !== "function") return;
      await evseAction(ev.evse_id, ev.connected_vehicle ? "unplug" : "plug");
      setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
    });

    document.getElementById("twin-model-select")?.addEventListener("change", async (ev) => {
      const m = ev.target.value;
      if (typeof plugPresetEV === "function") await plugPresetEV(selectedId, m);
      setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
    });

    dlg.querySelectorAll(".twin-cap-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const raw = btn.getAttribute("data-cap");
        if (typeof toggleEvseCapPin === "function") await toggleEvseCapPin(selectedId, raw ? Number(raw) : null);
        setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
      });
    });

    dlg.addEventListener("keydown", (ev) => {
      const key = (ev.key || "").toLowerCase();
      if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
        const idx = BAYS.findIndex((b) => b.id === selectedId);
        const next = ev.key === "ArrowRight" ? (idx + 1) % BAYS.length : (idx - 1 + BAYS.length) % BAYS.length;
        selectedId = BAYS[next].id;
        patchTwinScene(window._lastSnapshot);
        ev.preventDefault();
      } else if (ev.key === "Enter") {
        const plugBtn = document.getElementById("twin-plug-btn");
        if (plugBtn) plugBtn.click();
        ev.preventDefault();
      } else if (key === "s") {
        const solBtn = document.getElementById("twin-btn-solar");
        if (solBtn) solBtn.click();
        ev.preventDefault();
      } else if (key === "f") {
        const fltBtn = document.getElementById("twin-btn-fault");
        if (fltBtn) fltBtn.click();
        ev.preventDefault();
      } else if (key === "r") {
        const rstBtn = document.getElementById("twin-btn-reset");
        if (rstBtn) rstBtn.click();
        ev.preventDefault();
      }
    });

    document.getElementById("twin-btn-solar")?.addEventListener("click", async () => {
      const cur = Number((window._lastSnapshot && window._lastSnapshot.solar_generation_a) || 0);
      const next = cur >= 10 ? 0 : 15;
      await fetch("/api/solar", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ solar_generation_a: next }) });
      if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
      setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
    });

    document.getElementById("twin-btn-hvac")?.addEventListener("click", async () => {
      if (typeof triggerScenario === "function") await triggerScenario("hvac_surge");
      if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
      setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
    });

    document.getElementById("twin-btn-fault")?.addEventListener("click", async () => {
      if (typeof setAgentMode === "function") await setAgentMode("auto");
      await fetch(`/api/evse/${encodeURIComponent(selectedId)}/fault?active=true`, { method: "POST" });
      if (typeof showActionToast === "function") showActionToast(lbl(`${String(selectedId).toUpperCase()} fault injected — AI auto-healing (< 2s)`, `${String(selectedId).toUpperCase()} arıza verildi — AI < 2 sn'de onaracak`));
      if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
      setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
    });

    document.getElementById("twin-btn-reset")?.addEventListener("click", async () => {
      if (typeof resetDemo === "function") await resetDemo();
      setTimeout(() => patchTwinScene(window._lastSnapshot), 220);
    });

    document.getElementById("twin-btn-pause")?.addEventListener("click", () => {
      twinAutoRefresh = !twinAutoRefresh;
      const btn = document.getElementById("twin-btn-pause");
      if (btn) btn.textContent = twinAutoRefresh ? lbl("⏸ Pause", "⏸ Duraklat") : lbl("▶ Resume", "▶ Devam");
      if (twinAutoRefresh) patchTwinScene(window._lastSnapshot);
    });
  }

  function patchTwinScene(snap) {
    const dlg = document.getElementById("digital-twin-modal");
    if (!dlg || !snap) return;
    const base = assetBase();
    const evMap = Object.fromEntries((snap.evses || []).filter((e) => e && e.evse_id).map((e) => [e.evse_id, e]));
    const models = window._evModels || { "evse-1": "Togg T10X", "evse-2": "Tesla Model 3", "evse-3": "Renault Zoe", "evse-4": "BYD Atto 3" };

    const totalA = Number(snap.managed_total_a || 0).toFixed(1);
    const limitA = Number(snap.effective_feeder_limit_a || snap.feeder_limit_a || 100).toFixed(0);
    const feederLimitA = Number(snap.feeder_limit_a || 100).toFixed(0);
    const baseA = Number(snap.base_load_a || 0).toFixed(1);
    const solarA = Number(snap.solar_generation_a || 0).toFixed(0);
    const bessA = Number(snap.bess_discharge_a || 0).toFixed(0);
         const bessSoc = Number(snap.bess_soc_pct || 80).toFixed(0);
     const v2gA = Number(snap.v2g_total_a || 0).toFixed(0);
     const autoBess = Boolean(snap.auto_bess_enabled);
     const autoThermal = Boolean(snap.auto_thermal_enabled);
    const tempC = Number(snap.transformer_temp_c || 45).toFixed(0);
    const voltV = Number(snap.voltage_v || 400).toFixed(0);
    const managedKw = Number(snap.managed_power_kw || 0).toFixed(1);
    const unmanagedKw = Number(snap.unmanaged_power_kw || 0).toFixed(1);
    const tariffTier = String(snap.tariff_tier || "standard");
    const tariffRate = Number(snap.tariff_rate_per_kwh || 0).toFixed(2);
    const netBaseA = Number(snap.net_base_load_a || 0).toFixed(1);
    const totalEnergy = Number(snap.total_energy_kwh || 0).toFixed(2);
    const costSaved = Number(snap.estimated_cost_saved_tl || 0).toFixed(2);
    const co2Avoided = Number((snap.total_energy_kwh || 0) * 0.42).toFixed(2);
    const safetyMargin = Number(snap.safety_margin_a || 1).toFixed(1);
    const peakShaved = Math.max(0, Number(snap.unmanaged_total_a || 0) - Number(snap.managed_total_a || 0)).toFixed(1);
    const exceedPct = Number((snap.kpis && snap.kpis.exceedance_pct) || 0).toFixed(1);
    const throttleMs = Number((snap.kpis && snap.kpis.avg_throttle_latency_ms) || 0).toFixed(0);
    const nightUtil = Number((snap.kpis && snap.kpis.night_utilization_pct) || 0).toFixed(1);
    const lastRecov = (snap.kpis && snap.kpis.last_offline_recovery_s);
    const recovStr = lastRecov == null ? "n/a" : Number(lastRecov).toFixed(1) + " s";
    const congRisk = String((snap.forecast && snap.forecast.congestion_risk) || "low");
    const agentMode = String(snap.agent_mode || "shadow");
    const agentCap = snap.agent_cap_a == null ? "none" : Number(snap.agent_cap_a).toFixed(0) + " A";
    const adminOv = Boolean(snap.admin_override);
    const mqttOk = Boolean(snap.mqtt_connected);
    const agentApplyCount = Number(snap.agent_apply_count || 0);
    const agentInsightCount = (snap.agent_insights || []).length;
    const predBase5m = Number((snap.forecast && snap.forecast.predicted_base_5m_a) || snap.base_load_a || 0).toFixed(1);
    const grossLoad = Math.max(0.1, Number(snap.base_load_a || 0) + Number(snap.managed_ev_load_a || 0));
    const solarShare = Math.min(100, (Number(snap.solar_generation_a || 0) / grossLoad) * 100).toFixed(1);
    const freqHz = Number(snap.frequency_hz || 50).toFixed(2);
    const pf = Number(snap.power_factor || 0.98).toFixed(2);
    const derating = Number(tempC) >= 65;
    const tempColor = Number(tempC) >= 78 ? "#f87171" : derating ? "#fbbf24" : "#cbd5e1";
    const snapTs = snap && snap.timestamp ? new Date(snap.timestamp).getTime() : Date.now();
    const ageS = Math.max(0, (Date.now() - snapTs) / 1000);
    const stale = ageS > 5;
    const hud = document.getElementById("twin-hud");
    if (hud) {
      const connCount = (snap.evses || []).filter((e) => e && e.connected_vehicle).length;
      const evLoadA = (snap.evses || []).reduce((s, e) => s + Number(e && e.current_a || 0), 0).toFixed(1);
      const peakEvA = (snap.evses || []).reduce((m, e) => Math.max(m, Number(e && e.current_a || 0)), 0).toFixed(1);
      const connEvses = (snap.evses || []).filter((e) => e && e.connected_vehicle);
      const faultedCount = (snap.evses || []).filter((e) => e && e.status === "offline").length;
      const readyCount = connEvses.filter((e) => Number(e.soc_pct || 0) >= Number(e.target_soc_pct || 80)).length;
      const avgSoc = connEvses.length ? (connEvses.reduce((s, e) => s + Number(e.soc_pct || 0), 0) / connEvses.length).toFixed(0) : "0";
      const minSoc = connEvses.length ? Math.min(...connEvses.map((e) => Number(e.soc_pct || 0))).toFixed(0) : "0";
      const ratio = Number(limitA) > 0 ? Number(totalA) / Number(limitA) : 0;
      hud.classList.toggle("warn", ratio >= 0.85 && ratio < 0.99);
      hud.classList.toggle("crit", ratio >= 0.99);
      const stage = document.getElementById("twin-stage");
      if (stage) stage.classList.toggle("peak", ratio >= 0.99);
      const phases = (snap.phase_loads_a && typeof snap.phase_loads_a === "object") ? snap.phase_loads_a : { L1: 0, L2: 0, L3: 0 };
      const phVals = [Number(phases.L1 || 0), Number(phases.L2 || 0), Number(phases.L3 || 0)];
      const imb = (Math.max(...phVals) - Math.min(...phVals)).toFixed(1);
      const ph = `L1 ${phVals[0].toFixed(0)} · L2 ${phVals[1].toFixed(0)} · L3 ${phVals[2].toFixed(0)} · Imb ${imb} A`;
      const headroomA = Math.max(0, Number(limitA) - Number(totalA)).toFixed(1);
      hud.innerHTML = `<span class="twin-live-dot"></span><strong style="color:#5eead4;">⚡ Feeder: ${totalA} / ${limitA} A (limit ${feederLimitA} A)</strong><span>⚡ ${managedKw} kW (unmanaged ${unmanagedKw} kW)</span><span style="color:#fcd34d;">💰 ${tariffTier} (${tariffRate} TL/kWh)</span><span>🔋 ${totalEnergy} kWh</span><span>💰 ${costSaved} TL saved</span><span>🌱 ${co2Avoided} kg CO₂ (${Number((snap.co2_avoided_trees_eq) || 0).toFixed(1)} trees)</span><span>EVs: ${connCount}/4</span>${connCount ? `<span>EV Load: ${evLoadA} A</span>` : ""}${faultedCount ? `<span style="color:#f87171;">Faults: ${faultedCount}</span>` : ""}<span>Peak EV: ${peakEvA} A</span><span>Avg SoC: ${avgSoc}%</span>${connCount ? `<span>Min SoC: ${minSoc}%</span>` : ""}${connCount ? `<span>Ready: ${readyCount}/${connCount}</span>` : ""}<span>Base: ${baseA} A</span><span>Net Base: ${netBaseA} A</span><span style="color:#fcd34d;">☀ ${solarA}A (${solarShare}%) · 🔋 ${bessA}A (SoC ${bessSoc}%)${Number(v2gA) > 0 ? ` · ⚡V2G ${v2gA}A` : ""} · AutoBESS ${autoBess ? 'ON' : 'OFF'} · AutoThermal ${autoThermal ? 'ON' : 'OFF'}</span><span style="color:${tempColor};">🌡 ${tempC}°C${derating ? ' ⚠ DERATING' : ''}</span><span>⚡ ${voltV}V</span><span style="color:#94a3b8;">ƒ ${freqHz} Hz · PF ${pf}</span><span style="color:${mqttOk ? '#4ade80' : '#f87171'};">MQTT ${mqttOk ? 'connected' : 'offline'}</span><span style="color:${congRisk === 'high' ? '#f87171' : congRisk === 'medium' ? '#fbbf24' : '#94a3b8'};">Congestion: ${congRisk}</span><span>Pred Base 5m: ${predBase5m} A</span><span>Agent: ${agentMode} · cap ${agentCap}${adminOv ? ' · admin override' : ''} · applies ${agentApplyCount} · insights ${agentInsightCount}</span><span style="color:#94a3b8;">${ph}</span><span style="color:#5eead4;">Headroom ${headroomA} A (${Math.round((Number(headroomA) / Number(limitA)) * 100)}%)</span><span>Peak Shaved ${peakShaved} A</span><span>Safety Margin ${safetyMargin} A</span><span>KPIs: exc ${exceedPct}% (n=${Number((snap.kpis && snap.kpis.exceedance_count) || 0)}) · thr ${throttleMs} ms (last ${Number((snap.kpis && snap.kpis.last_throttle_latency_ms) || 0).toFixed(0)}) · night ${nightUtil}% · recov ${recovStr} · cycles ${Number((snap.kpis && snap.kpis.total_cycles) || 0)}</span><span style="color:${mqttOk ? '#22c55e' : '#f87171'};">MQTT ${mqttOk ? 'online' : 'offline'}</span><span style="color:${stale ? '#f87171' : '#64748b'};">⏱ ${new Date().toLocaleTimeString()}${stale ? ' · stale ' + ageS.toFixed(0) + 's' : ''}</span>`;
    }
    const hint = document.getElementById("twin-hint");
    if (hint) hint.textContent = lbl("Click cars · ←/→ bays · S solar · F fault · R reset", "Araçlara tıkla · ←/→ bölmeler · S güneş · F arıza · R sıfırla");

    BAYS.forEach((b) => {
      const e = evMap[b.id] || { evse_id: b.id, connected_vehicle: false, current_a: 0, soc_pct: 50, status: "idle" };
      const slot = dlg.querySelector(`[data-twin-bay="${b.id}"]`);
      const carImg = dlg.querySelector(`[data-twin-car="${b.id}"]`);
      const pill = dlg.querySelector(`[data-twin-pill="${b.id}"]`);
      const mdlEl = dlg.querySelector(`[data-twin-model="${b.id}"]`);
      const emptyEl = dlg.querySelector(`[data-twin-empty="${b.id}"]`);
      if (!slot || !carImg || !pill) return;

      const isConn = Boolean(e.connected_vehicle);
      const isOff = e.status === "offline";
      const cur = Number(e.current_a || 0);
      const model = models[b.id] || "Tesla Model 3";
      const sp = CAR_SPRITES[model] || CAR_SPRITES["Tesla Model 3"];

      slot.classList.toggle("empty", !isConn);
      slot.classList.toggle("charging", isConn && cur > 0.1 && !isOff);
      slot.classList.toggle("selected", selectedId === b.id);
      slot.classList.toggle("faulted", isOff);
      const flowLine = dlg.querySelector(`#twin-flow-${b.id}`);
      if (flowLine) flowLine.classList.toggle("active", isConn && cur > 0.1 && !isOff);
      const wantSrc = `${base}${sp.file}`;
      if (carImg.getAttribute("src") !== wantSrc) carImg.setAttribute("src", wantSrc);
      carImg.style.filter = sp.filter === "none" ? "drop-shadow(0 8px 10px rgba(15,23,42,0.28))" : `${sp.filter} drop-shadow(0 8px 10px rgba(15,23,42,0.28))`;

      pill.className = `twin-bay-pill ${isOff ? "fault" : isConn ? "" : "idle"}`;
      pill.textContent = isOff
        ? `${String(b.id).toUpperCase()} · FAULT`
        : isConn
        ? `${String(b.id).toUpperCase()} · ${cur.toFixed(1)} A · ${Number(e.soc_pct || 0).toFixed(0)}%`
        : `${String(b.id).toUpperCase()} · ${lbl("IDLE", "BOŞ")}`;
      if (emptyEl) emptyEl.textContent = lbl("+ Plug EV", "+ Araç Bağla");
      const phaseBadge = dlg.querySelector(`[data-twin-phase="${b.id}"]`);
      if (phaseBadge) phaseBadge.textContent = isConn ? (Number(e.phases) === 1 ? `${e.assigned_phase || "L1"} · 1P` : "3P") : "";
      const socFill = dlg.querySelector(`[data-twin-socfill="${b.id}"]`);
      if (socFill) {
        const sp = Math.max(0, Math.min(100, Number(e.soc_pct || 0)));
        socFill.style.width = `${sp}%`;
        const socColor = sp < 20 ? "#ef4444" : sp < 50 ? "#f59e0b" : "#14b8a6";
        socFill.style.background = socColor;
      }
      const socTarget = dlg.querySelector(`[data-twin-soctarget="${b.id}"]`);
      if (socTarget) socTarget.style.left = `${Math.max(0, Math.min(100, Number(e.target_soc_pct || 80)))}%`;
      if (mdlEl) mdlEl.textContent = `${model}${e.manual_cap_a != null ? ` 📌${Number(e.manual_cap_a).toFixed(0)}A` : ""}`;
    });

    const sel = evMap[selectedId] || (snap.evses || [])[0];
    if (!sel) return;
    dlg.querySelectorAll(".twin-bay-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-select-bay") === sel.evse_id);
    });
    const plugBtn = document.getElementById("twin-plug-btn");
    if (plugBtn) {
      plugBtn.textContent = sel.connected_vehicle ? lbl("🔌 Unplug Car", "🔌 Aracı Çıkar") : lbl("🚗 Plug Car", "🚗 Araç Bağla");
      plugBtn.className = `twin-pill-btn ${sel.connected_vehicle ? "danger" : "active"}`;
    }
    const selEl = document.getElementById("twin-model-select");
    const curModel = models[sel.evse_id] || "Tesla Model 3";
    if (selEl && document.activeElement !== selEl && selEl.value !== curModel) {
      selEl.value = curModel;
    }
    const capLbl = document.getElementById("twin-cap-lbl");
    if (capLbl) capLbl.textContent = lbl("Bay Cap:", "Amper Sınırı:");
    const pinVal = sel.manual_cap_a != null ? Number(sel.manual_cap_a) : null;
    dlg.querySelectorAll(".twin-cap-btn").forEach((btn) => {
      const raw = btn.getAttribute("data-cap");
      const v = raw ? Number(raw) : null;
      btn.classList.toggle("active", pinVal === v);
      if (v === null) btn.textContent = lbl("Auto", "Oto");
    });
    const sLbl = document.getElementById("twin-scen-lbl");
    if (sLbl) sLbl.textContent = lbl("Live Scenarios:", "Canlı Senaryo:");
    const solBtn = document.getElementById("twin-btn-solar");
    if (solBtn) {
      const solOn = Number(snap.solar_generation_a || 0) >= 10;
      solBtn.classList.toggle("active", solOn);
      solBtn.textContent = solOn ? lbl("☀ Solar: 15 A", "☀ Güneş: 15 A") : lbl("☀ Solar +15 A", "☀ Güneş +15 A");
    }
    const fltBtn = document.getElementById("twin-btn-fault");
    if (fltBtn) fltBtn.textContent = lbl(`🛡️ Fault ${String(sel.evse_id).toUpperCase()} (Auto-Heal)`, `🛡️ ${String(sel.evse_id).toUpperCase()} Arıza (Oto-Onarım)`);
    const rstBtn = document.getElementById("twin-btn-reset");
    if (rstBtn) rstBtn.textContent = lbl("↺ Reset", "↺ Sıfırla");
  }

  function openInteractiveDigitalTwin() {
    twinAutoRefresh = true;
    injectTwinStyles();
    let dlg = document.getElementById("digital-twin-modal");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "digital-twin-modal";
      dlg.className = "ocpp-modal";
      dlg.style.maxWidth = "920px";
      document.body.appendChild(dlg);
    }
    buildTwinDomOnce(dlg);
    const title = document.getElementById("digital-twin-title");
    if (title) title.textContent = lbl("Interactive 3D Substation Digital Twin · Click Cars to Control", "İnteraktif 3B Trafo Dijital İkizi · Araçlara Tıklayarak Yönetin");
    patchTwinScene(window._lastSnapshot || {});
    if (!dlg.open) dlg.showModal();
  }

  window.openInteractiveDigitalTwin = openInteractiveDigitalTwin;
  window.renderTwinScene = patchTwinScene;

  setInterval(() => {
    const dlg = document.getElementById("digital-twin-modal");
    if (dlg && dlg.open && window._lastSnapshot && twinAutoRefresh) patchTwinScene(window._lastSnapshot);
  }, 1500);
})();
