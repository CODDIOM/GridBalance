/**
 * "AI Planner" view: ML base-load forecast + cost-aware predictive charging plan.
 * Injects its own tab and page so index.html stays small. Data comes from /api/ai/* (live backend or demo-sim).
 */
(function () {
  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const L = (en, tr) => (isTr() ? tr : en);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const hhmm = (h) => { const m = Math.round(((h % 24) + 24) % 24 * 60); return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };
  const dur = (min) => `${Math.floor(min / 60)}h ${String(Math.round(min % 60)).padStart(2, "0")}m`;
  const COLORS = ["#0d9488", "#0284c7", "#7c6cf0", "#f59e0b"];
  let chart = null, timer = null, modelCard = null, parkWindow = "overnight", objective = "cost", lastPlan = null;

  function build() {
    const nav = document.querySelector(".main-nav");
    const container = document.querySelector("main.container");
    if (!nav || !container || document.getElementById("view-ai")) return;
    const btn = document.createElement("button");
    btn.className = "nav-tab";
    btn.id = "nav-ai-tab";
    btn.textContent = `🧠 ${L("AI Planner", "Yapay Zekâ")}`;
    btn.onclick = () => window.switchPage("ai", btn);
    nav.appendChild(btn);
    const view = document.createElement("div");
    view.id = "view-ai";
    view.className = "view-section hidden";
    view.innerHTML = bodyHtml();
    container.appendChild(view);
    bindControls();
    const orig = window.switchPage;
    window.switchPage = function (page, b) {
      orig(page, b);
      if (page === "ai") { refresh(); startTimer(); } else stopTimer();
    };
  }

  function bodyHtml() {
    return `
      <section class="ai-stats" id="ai-stats"></section>
      <section class="ai-grid">
        <div class="card ai-card ai-chart-card">
          <div class="card-header">
            <div><h2>${L("24 h Predictive Charging Plan", "24 Saatlik Öngörülü Şarj Planı")}</h2><span class="ai-sub">${L("ML base-load forecast + EPDK 3-tier ToU optimizer", "ML baz yük tahmini + EPDK 3 zamanlı tarife eniyileyici")}</span></div>
            <div class="ai-chart-actions">
              <label class="ai-whatif">${L("Parking", "Park")}
                <select id="ai-window"><option value="asis" ${parkWindow === "asis" ? "selected" : ""}>${L("as configured", "cihaz ayarı")}</option><option value="overnight" ${parkWindow === "overnight" ? "selected" : ""}>${L("overnight (07:00)", "gece boyu (07:00)")}</option><option value="12" ${parkWindow === "12" ? "selected" : ""}>12 h</option><option value="24" ${parkWindow === "24" ? "selected" : ""}>24 h</option></select></label>
              <label class="ai-whatif">${L("Objective", "Amaç")}
                <select id="ai-objective" title="${L("Cost-optimal, carbon-optimal or balanced slot order", "Maliyet, karbon veya dengeli dilim sırası")}"><option value="cost" ${objective === "cost" ? "selected" : ""}>${L("Cost", "Maliyet")}</option><option value="carbon" ${objective === "carbon" ? "selected" : ""}>${L("Carbon", "Karbon")}</option><option value="balanced" ${objective === "balanced" ? "selected" : ""}>${L("Balanced", "Dengeli")}</option></select></label>
              <span class="badge" id="ai-advisory">${L("Advisory", "Danışman")}</span>
              <button type="button" class="badge action-btn" id="btn-ai-export" title="${L("Download 24h Schedule CSV", "24 Saatlik Planı CSV İndir")}">&#8681; CSV</button>
              <button type="button" class="badge action-btn" id="btn-ai-export-json" title="${L("Download 24h Plan JSON", "24 Saatlik Planı JSON İndir")}">&#8681; JSON</button>
              <button type="button" class="badge action-btn ai-apply-btn" id="btn-ai-apply">${L("Apply Plan", "Planı Uygula")}</button>
            </div>
          </div>
          <div class="ai-chart-wrap"><canvas id="aiPlanChart"></canvas></div>
          <p class="ai-note">${L("Bars = planned EV amps stacked by bay. Lines = ML base load, remaining feeder headroom, and EPDK tariff (right axis).", "Çubuklar = EVSE bazında planlanan amper. Çizgiler = ML baz yük, kalan EV kapasitesi ve tarife (sağ eksen).")}</p>
        </div>
        <div class="card ai-card"><div class="card-header"><h2>${L("Per-vehicle plan", "Araç bazlı plan")}</h2><span class="badge" id="ai-evs-badge">—</span></div><div id="ai-evs" class="ai-evs"></div></div>
      </section>
      <section class="ai-grid ai-grid-bottom">
        <div class="card ai-card"><div class="card-header"><h2>${L("Model card · validation on held-out data", "Model kartı · ayrık veri doğrulaması")}</h2><span class="badge" id="ai-model-gain">${L("Leave-One-Out CV", "Ayrık Veri CV")}</span></div><div id="ai-model"></div></div>
        <div class="card ai-card"><div class="card-header"><h2>${L("How it decides", "Nasıl karar veriyor")}</h2><span class="badge">${L("4-Stage Pipeline", "4 Aşamalı Akış")}</span></div>
          <div class="ai-pipeline">
            <div class="ai-pipe-step"><span class="ai-pipe-num">01</span><div><strong>${L("Forecast", "Tahmin")}</strong><p>${L("Ridge regression on 24 h Fourier harmonics corrected by live meter offset across 3 real datasets.", "3 gerçek veri setiyle eğitilmiş 24 saatlik Fourier harmonikleri ve canlı sayaç düzeltmesi.")}</p></div></div>
            <div class="ai-pipe-step"><span class="ai-pipe-num">02</span><div><strong>${L("Headroom", "Boşluk")}</strong><p>${L("Feeder limit − 1 A safety margin − predicted net base load for each 30-min slot.", "Her 30 dk dilim için şebeke limiti − 1 A pay − tahmini net baz yük.")}</p></div></div>
            <div class="ai-pipe-step"><span class="ai-pipe-num">03</span><div><strong>${L("Schedule", "Çizelge")}</strong><p>${L("Water-fills cheapest EPDK slots before departure inside IEC 6–32 A bounds.", "Kalkış öncesi en ucuz EPDK dilimlerini IEC 6–32 A içinde doldurur.")}</p></div></div>
            <div class="ai-pipe-step"><span class="ai-pipe-num">04</span><div><strong>${L("Safety Guard", "Güvenlik")}</strong><p>${L("Flags unreachable SoC targets honestly; the 2 s closed loop keeps final breaker authority.", "Ulaşılamaz hedefleri gizlemez; 2 sn kapalı döngü son sözü korur.")}</p></div></div>
          </div></div>
      </section>`;
  }

  async function updateEvSchedule(evseId, patch) {
    const headers = { "Content-Type": "application/json", ...(typeof authHeaders === "function" ? authHeaders() : {}) };
    await fetch(`/api/evse/${encodeURIComponent(evseId)}/action`, { method: "POST", headers, body: JSON.stringify({ action: "set_schedule", ...patch }) });
    if (patch.departure_minutes !== undefined && parkWindow !== "asis") {
      parkWindow = "asis";
      const winSel = document.getElementById("ai-window");
      if (winSel) winSel.value = "asis";
    }
    if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
    await refresh();
  }

  function bindControls() {
    document.getElementById("ai-window")?.addEventListener("change", (ev) => { parkWindow = ev.target.value; refresh(); });
    document.getElementById("ai-objective")?.addEventListener("change", (ev) => { objective = ev.target.value; refresh(); });
    document.getElementById("btn-ai-export")?.addEventListener("click", exportPlanCsv);
    document.getElementById("btn-ai-export-json")?.addEventListener("click", exportPlanJson);
    document.getElementById("btn-ai-apply")?.addEventListener("click", applyPlan);
    const evsBox = document.getElementById("ai-evs");
    evsBox?.addEventListener("change", (ev) => {
      if (ev.target.classList.contains("ai-ev-ctrl")) updateEvSchedule(ev.target.dataset.evse, { target_soc_pct: Number(ev.target.value) });
    });
    evsBox?.addEventListener("click", (ev) => {
      const btn = ev.target.closest(".ai-ev-urg-btn");
      if (btn) updateEvSchedule(btn.dataset.evse, { departure_minutes: Number(btn.dataset.dep) <= 60 ? 240 : 60 });
    });
  }

  function exportPlanCsv() {
    if (!lastPlan || !lastPlan.slots) return;
    const evIds = Object.keys(lastPlan.series_a || {});
    const header = ["slot_index", "time_hhmm", "net_base_a", "ev_headroom_a", "epdk_tariff_tl_kwh", "carbon_g_kwh", ...evIds.map((id) => `${id}_a`)].join(",");
    const rows = lastPlan.slots.map((s, i) => [i, hhmm(s.hour), Number(s.net_base_a).toFixed(1), Number(s.limit_for_ev_a).toFixed(1), Number(s.price_tl).toFixed(2), Number(s.carbon_g_per_kwh ?? 0).toFixed(1), ...evIds.map((id) => (lastPlan.series_a[id][i] || 0).toFixed(1))].join(","));
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "gridbalance_ai_plan_24h.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function exportPlanJson() {
    if (!lastPlan) return;
    const blob = new Blob([JSON.stringify(lastPlan, null, 2)], { type: "application/json;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "gridbalance_ai_plan_24h.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function syncLabels() {
    const btn = document.getElementById("nav-ai-tab");
    if (btn) btn.textContent = `🧠 ${L("AI Planner", "Yapay Zekâ")}`;
    const view = document.getElementById("view-ai");
    if (!view) return;
    if (chart) { chart.destroy(); chart = null; }
    view.innerHTML = bodyHtml();
    bindControls();
    if (!view.classList.contains("hidden")) refresh();
    else if (lastPlan) { renderStats(lastPlan); renderEvs(lastPlan); renderModel(); }
  }

  function stat(label, value, sub, tone) {
    return `<div class="kpi-card ai-stat ${tone || ""}"><span class="kpi-label">${label}</span><span class="kpi-value">${value}</span><span class="kpi-target">${sub}</span></div>`;
  }

  function renderStats(plan) {
    if (!plan || !plan.summary) return;
    const s = plan.summary, mae = modelCard && modelCard.validation ? modelCard.validation.mae_overall_a : null;
    const gain = mae ? Math.round((1 - mae.hybrid / mae.persistence) * 100) : null;
    const yrSavings = Math.round((s.savings_tl || 0) * 365).toLocaleString();
    const totalKwh = (plan.evses || []).reduce((acc, e) => acc + (e.need_kwh || 0), 0);
    const aiStats = document.getElementById("ai-stats");
    if (aiStats) aiStats.innerHTML =
      stat(L("Planned cost", "Planlı maliyet"), `${Number(s.planned_cost_tl || 0).toFixed(2)} TL`, `${L("vs", "karşı")} ${Number(s.asap_cost_tl || 0).toFixed(2)} TL ${L("charge-now", "hemen şarj")}`) +
      stat(L("Savings", "Tasarruf"), `${Number(s.savings_tl || 0).toFixed(2)} TL`, `−${Number(s.savings_pct || 0).toFixed(1)}% · CO₂ −${Number(s.co2_saved_kg || 0).toFixed(2)} kg · ~${yrSavings} TL/${L("yr", "yıl")}`, "good") +
      stat(L("Vehicles planned", "Planlanan araç"), String(s.evs_planned || 0), `${Number(totalKwh).toFixed(1)} kWh · ${s.all_feasible ? L("all targets reachable", "tüm hedeflere ulaşılır") : L("some targets unreachable", "bazı hedeflere ulaşılamaz")}`, s.all_feasible ? "" : "warn") +
      stat(L("Forecast error", "Tahmin hatası"), mae ? `${Number(mae.hybrid || 0).toFixed(1)} A` : "—", mae ? `${gain}% ${L("lower than persistence", "kalıcılığa göre düşük")} (${Number(mae.persistence || 0).toFixed(1)} A)` : "");
  }

  function renderEvs(plan) {
    if (!plan || !Array.isArray(plan.evses)) return;
    const box = document.getElementById("ai-evs");
    const badgeEl = document.getElementById("ai-evs-badge");
    if (badgeEl) badgeEl.textContent = `${plan.evses.length} ${L("scheduled", "planlandı")}`;
    if (!box) return;
    if (!plan.evses.length) { box.innerHTML = `<p class="ai-empty">${L("Plug in a vehicle on Chargers & Control to see its plan.", "Planı görmek için Şarj & Kontrol sayfasında bir araç takın.")}</p>`; return; }
    if (box.contains(document.activeElement) && document.activeElement.tagName === "SELECT") return;
    const models = window._evModels || {};
    box.innerHTML = plan.evses.map((e, i) => {
      const fin = e.finish_min === null ? "—" : hhmm(plan.now_hour + e.finish_min / 60);
      const badge = e.feasible ? `<span class="ai-badge ok">${L("target reachable", "hedefe ulaşılır")}</span>` : `<span class="ai-badge bad">${L("short by", "eksik")} ${Number(e.shortfall_kwh || 0).toFixed(1)} kWh</span>`;
      const model = models[e.evse_id] ? `<small class="ai-ev-model">${esc(models[e.evse_id])}</small>` : "";
      const gainPct = Math.max(0, Number(e.final_soc_pct || 0) - Number(e.soc_pct || 0));
      const tgt = Math.round(e.target_soc_pct);
      const targets = [70, 80, 90, 100];
      if (!targets.includes(tgt)) targets.push(tgt);
      targets.sort((a, b) => a - b);
      const tgtOpts = targets.map((p) => `<option value="${p}" ${p === tgt ? "selected" : ""}>${L("Target", "Hedef")} ${p}%</option>`).join("");
      const urgLbl = e.departure_minutes <= 60 ? L("Flex 4h", "Esnek 4s") : L("Urgent 1h", "Acil 1s");
      return `<div class="ai-ev" style="--ev:${COLORS[i % 4]}">
        <div class="ai-ev-top"><strong>${esc(String(e.evse_id).toUpperCase())} ${model}</strong>${badge}</div>
        <div class="ai-ev-soc-row"><span class="ai-ev-soc">${Number(e.soc_pct).toFixed(0)}% → <b>${Number(e.final_soc_pct).toFixed(0)}%</b> <small>(${L("target", "hedef")} ${Number(e.target_soc_pct).toFixed(0)}%)</small></span><span class="ai-ev-now">${L("Now", "Şimdi")} <b>${Number(e.now_current_a).toFixed(0)} A</b></span></div>
        <div class="ai-soc-track"><div class="ai-soc-cur" style="width:${Math.min(100, e.soc_pct)}%"></div><div class="ai-soc-gain" style="width:${Math.min(100 - e.soc_pct, gainPct)}%"></div></div>
        <div class="ai-ev-ctrls"><select class="ai-ev-ctrl" aria-label="Target SoC" data-evse="${esc(e.evse_id)}">${tgtOpts}</select><button type="button" class="ai-ev-urg-btn" data-evse="${esc(e.evse_id)}" data-dep="${e.departure_minutes}">${urgLbl}</button></div>
        <div class="ai-ev-foot">
          <div class="ai-ev-meta"><span>${L("Departs", "Kalkış")} ${dur(e.departure_minutes)}</span><span>${L("Done", "Bitiş")} ${fin}</span></div>
          <div class="ai-ev-cost">${Number(e.planned_cost_tl).toFixed(2)} TL <span>${L("vs", "karşı")} ${Number(e.asap_cost_tl).toFixed(2)} TL</span><em>−${Number(e.savings_tl).toFixed(2)} TL</em></div>
        </div></div>`;
    }).join("");
  }

  function renderModel() {
    const el = document.getElementById("ai-model");
    if (!el) return;
    if (!modelCard) { el.textContent = "—"; return; }
    const v = modelCard.validation, hs = v.horizons_h, rows = [["persistence", L("Persistence (hold last value)", "Kalıcılık (son değer)")], ["ridge", L("Ridge (time-of-day only)", "Ridge (yalnız saat)")], ["hybrid", L("Hybrid (ridge + live correction)", "Hibrit (ridge + canlı düzeltme)")]];
    const gain = Math.round((1 - v.mae_overall_a.hybrid / v.mae_overall_a.persistence) * 100);
    const gainPill = document.getElementById("ai-model-gain");
    if (gainPill) gainPill.textContent = L(`−${gain}% MAE vs baseline`, `−${gain}% MAE (baz farkı)`);
    const head = hs.map((h) => `<th>+${h} h</th>`).join("");
    const body = rows.map(([k, name]) => `<tr class="${k === "hybrid" ? "best" : ""}"><td>${name}</td>${hs.map((h) => `<td>${Number(v.mae_a[k][String(h)]).toFixed(1)}</td>`).join("")}<td><b>${Number(v.mae_overall_a[k]).toFixed(1)}</b></td></tr>`).join("");
    el.innerHTML = `<table class="ai-table"><thead><tr><th>${L("MAE (A)", "MAE (A)")}</th>${head}<th>${L("overall", "genel")}</th></tr></thead><tbody>${body}</tbody></table>
      <p class="ai-note">${L("Leave-one-dataset-out on", "Bir veri seti dışarıda bırakılarak doğrulama:")} ${modelCard.training.samples} ${L("hourly samples from 3 real datasets (indicative validation).", "saatlik örnek, 3 gerçek veri setinden (gösterge doğrulaması).")}</p>`;
  }

  function renderChart(plan) {
    if (!plan || !Array.isArray(plan.slots) || !plan.series_a) return;
    const canvas = document.getElementById("aiPlanChart");
    if (!canvas || typeof Chart === "undefined") return;
    const labels = plan.slots.map((s) => hhmm(s.hour));
    const bars = Object.keys(plan.series_a).map((id, i) => ({ type: "bar", label: String(id).toUpperCase(), data: plan.series_a[id], backgroundColor: COLORS[i % 4], borderRadius: 4, maxBarThickness: 18, stack: "ev", yAxisID: "y", order: 2 }));
    const lines = [
      { type: "line", label: L("Net base load (A)", "Net baz yük (A)"), data: plan.slots.map((s) => s.net_base_a), borderColor: "#475569", backgroundColor: "rgba(100,116,139,0.12)", borderWidth: 2, fill: true, pointRadius: 0, tension: 0.32, stack: "base", yAxisID: "y", order: 1 },
      { type: "line", label: L("EV capacity (A)", "EV kapasitesi (A)"), data: plan.slots.map((s) => s.limit_for_ev_a), borderColor: "#0284c7", borderDash: [5, 4], borderWidth: 2, pointRadius: 0, tension: 0.32, stack: "headroom", yAxisID: "y", order: 1 },
      { type: "line", label: L("Tariff (TL/kWh)", "Tarife (TL/kWh)"), data: plan.slots.map((s) => s.price_tl), borderColor: "#d97706", backgroundColor: "rgba(217,119,6,0.06)", borderWidth: 2, fill: true, stepped: true, pointRadius: 0, stack: "tariff", yAxisID: "y2", order: 1 },
    ];
    const totalCap = Math.max(Number(window._lastFeederLimitA || 100), (plan.slots[0]?.limit_for_ev_a || 0) + (plan.slots[0]?.net_base_a || 0));
    const yMax = Math.max(110, Math.ceil((totalCap * 1.08) / 10) * 10);
    const data = { labels, datasets: [...bars, ...lines] };
    if (chart) {
      chart.options.scales.y.max = yMax;
      chart.options.scales.y.ticks.stepSize = yMax > 140 ? 40 : 20;
      chart.data = data;
      chart.update("none");
      return;
    }
    chart = new Chart(canvas, {
      data, options: {
        responsive: true, maintainAspectRatio: false, animation: { duration: 350 }, interaction: { mode: "index", intersect: false },
        scales: {
          x: { stacked: true, ticks: { maxTicksLimit: 12, font: { size: 10 }, color: "#475569" }, grid: { display: false } },
          y: { stacked: true, beginAtZero: true, max: yMax, title: { display: true, text: "A", font: { size: 10, weight: "600" } }, ticks: { stepSize: yMax > 140 ? 40 : 20, font: { size: 10 }, color: "#475569" }, grid: { color: "rgba(15,23,42,0.06)" } },
          y2: { position: "right", beginAtZero: true, grid: { drawOnChartArea: false }, title: { display: true, text: "TL/kWh", font: { size: 10, weight: "600" } }, ticks: { font: { size: 10 }, color: "#b45309" } },
        },
        plugins: {
          legend: { labels: { usePointStyle: true, pointStyleWidth: 8, boxWidth: 8, font: { size: 11, weight: "600" }, color: "#334155" } },
          tooltip: { backgroundColor: "#0b1324", padding: 10, cornerRadius: 8 },
        },
      },
    });
  }

  async function applyPlan() {
    const btn = document.getElementById("btn-ai-apply");
    const badge = document.getElementById("ai-advisory");
    if (btn) btn.disabled = true;
    try {
      const headers = typeof authHeaders === "function" ? authHeaders() : {};
      const res = await fetch(`/api/ai/apply?window=${encodeURIComponent(parkWindow)}&objective=${encodeURIComponent(objective)}`, { method: "POST", headers });
      const data = await res.json();
      if (data.applied) {
        const updated = Array.isArray(data.evses_updated) ? data.evses_updated : [];
        const msg = L(`Applied AI plan to ${updated.length} EVSE(s)`, `Yapay zekâ planı ${updated.length} EVSE'ye uygulandı`);
        if (badge) { badge.textContent = L("Applied · schedules & OCPP caps synced", "Uygulandı · çizelge & OCPP sınırları eşitlendi"); badge.classList.add("applied"); }
        if (typeof showActionToast === "function") showActionToast(msg);
        await refresh();
      } else if (typeof showActionToast === "function") {
        showActionToast(data.reason || L("No active EVSEs to schedule", "Planlanacak aktif EVSE yok"));
      }
    } catch (err) { console.warn("AI apply failed", err); }
    finally { if (btn) btn.disabled = false; }
  }

  async function refresh() {
    try {
      if (!modelCard) modelCard = await (await fetch("/api/ai/model")).json();
      const plan = await (await fetch(`/api/ai/plan?window=${encodeURIComponent(parkWindow)}&objective=${encodeURIComponent(objective)}`)).json();
      lastPlan = plan;
      renderStats(plan); renderEvs(plan); renderModel(); renderChart(plan);
      if (chart) chart.resize();
    } catch (err) { console.warn("AI planner refresh failed", err); }
  }
  const startTimer = () => { stopTimer(); timer = setInterval(refresh, 6000); };
  const stopTimer = () => { if (timer) clearInterval(timer); timer = null; };

  window._syncAiViewLabels = syncLabels;
  build();
})();
