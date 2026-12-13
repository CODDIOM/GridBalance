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
  let chart = null, timer = null, modelCard = null, parkWindow = "overnight";

  function build() {
    const nav = document.querySelector(".main-nav");
    const container = document.querySelector("main.container");
    if (!nav || !container || document.getElementById("view-ai")) return;
    const btn = document.createElement("button");
    btn.className = "nav-tab";
    btn.id = "nav-ai-tab";
    btn.textContent = `🧠 ${L("AI Planner", "Yapay Zekâ Planlayıcı")}`;
    btn.onclick = () => window.switchPage("ai", btn);
    nav.appendChild(btn);
    const view = document.createElement("div");
    view.id = "view-ai";
    view.className = "view-section hidden";
    view.innerHTML = `
      <section class="ai-stats" id="ai-stats"></section>
      <section class="ai-grid">
        <div class="card ai-card ai-chart-card">
          <div class="card-header"><h2>${L("24 h Predictive Charging Plan", "24 Saatlik Öngörülü Şarj Planı")}</h2>
            <label class="ai-whatif">${L("What-if: vehicles stay parked", "Ya olursa: araçlar park halinde kalır")}
              <select id="ai-window"><option value="asis">${L("as configured on chargers", "şarj cihazındaki süre kadar")}</option><option value="overnight" selected>${L("overnight (until 07:00)", "gece boyu (07:00'a kadar)")}</option><option value="12">12 h</option><option value="24">24 h</option></select></label>
            <span class="badge" id="ai-advisory">${L("Advisory · real-time balancer keeps final authority", "Danışman · son söz gerçek zamanlı dengeleyicide")}</span>
            <button type="button" class="badge action-btn ai-apply-btn" id="btn-ai-apply">${L("Apply Plan", "Planı Uygula")}</button></div>
          <div class="ai-chart-wrap"><canvas id="aiPlanChart"></canvas></div>
          <p class="ai-note">${L("Bars = planned amps per EVSE. Lines = ML-forecast net base load, the headroom left for EVs, and the tariff (right axis).", "Çubuklar = EVSE başına planlanan amper. Çizgiler = ML tahmini net baz yük, EV'lere kalan boşluk ve tarife (sağ eksen).")}</p>
        </div>
        <div class="card ai-card"><div class="card-header"><h2>${L("Per-vehicle plan", "Araç bazlı plan")}</h2></div><div id="ai-evs" class="ai-evs"></div></div>
      </section>
      <section class="ai-grid ai-grid-bottom">
        <div class="card ai-card"><div class="card-header"><h2>${L("Model card · validation on held-out data", "Model kartı · ayrık veri doğrulaması")}</h2></div><div id="ai-model"></div></div>
        <div class="card ai-card"><div class="card-header"><h2>${L("How it decides", "Nasıl karar veriyor")}</h2></div>
          <ol class="ai-steps">
            <li><strong>${L("Forecast", "Tahmin")}</strong> — ${L("ridge regression on 24 h Fourier features, corrected by the live reading and trained on 3 real datasets, plus a typical PV curve.", "24 saatlik Fourier özellikleri üzerinde ridge regresyon; canlı ölçümle düzeltilir, 3 gerçek veri setiyle eğitilmiştir. Tipik PV eğrisi eklenir.")}</li>
            <li><strong>${L("Headroom", "Boşluk")}</strong> — ${L("feeder limit − 1 A margin − forecast net base load, for every 30-min slot.", "şebeke limiti − 1 A pay − tahmini net baz yük, her 30 dk dilim için.")}</li>
            <li><strong>${L("Schedule", "Çizelge")}</strong> — ${L("each EV fills the cheapest EPDK slots before departure, always 0 A or 6–32 A.", "her araç kalkıştan önce en ucuz EPDK dilimlerini doldurur; akım daima 0 A veya 6–32 A.")}</li>
            <li><strong>${L("Honesty", "Dürüstlük")}</strong> — ${L("if the target is physically unreachable, the plan says so instead of hiding it.", "hedefe fiziksel olarak ulaşılamıyorsa plan bunu gizlemez, açıkça belirtir.")}</li>
          </ol></div>
      </section>`;
    container.appendChild(view);
    document.getElementById("ai-window").addEventListener("change", (ev) => { parkWindow = ev.target.value; refresh(); });
    document.getElementById("btn-ai-apply").addEventListener("click", applyPlan);
    const orig = window.switchPage;
    window.switchPage = function (page, b) {
      orig(page, b);
      if (page === "ai") { refresh(); startTimer(); } else stopTimer();
    };
  }

  function stat(label, value, sub, tone) {
    return `<div class="kpi-card ai-stat ${tone || ""}"><span class="kpi-label">${label}</span><span class="kpi-value">${value}</span><span class="kpi-target">${sub}</span></div>`;
  }

  function renderStats(plan) {
    const s = plan.summary, mae = modelCard ? modelCard.validation.mae_overall_a : null;
    const gain = mae ? Math.round((1 - mae.hybrid / mae.persistence) * 100) : null;
    document.getElementById("ai-stats").innerHTML =
      stat(L("Planned cost", "Planlı maliyet"), `${s.planned_cost_tl.toFixed(2)} TL`, `${L("vs", "karşı")} ${s.asap_cost_tl.toFixed(2)} TL ${L("charge-now", "hemen şarj")}`) +
      stat(L("Savings", "Tasarruf"), `${s.savings_tl.toFixed(2)} TL`, `−${s.savings_pct.toFixed(1)} %`, "good") +
      stat(L("Vehicles planned", "Planlanan araç"), String(s.evs_planned), s.all_feasible ? L("all targets reachable", "tüm hedeflere ulaşılır") : L("some targets unreachable", "bazı hedeflere ulaşılamaz"), s.all_feasible ? "" : "warn") +
      stat(L("Forecast error", "Tahmin hatası"), mae ? `${mae.hybrid.toFixed(1)} A` : "—", mae ? `${gain}% ${L("lower than persistence", "kalıcılığa göre düşük")} (${mae.persistence.toFixed(1)} A)` : "");
  }

  function renderEvs(plan) {
    const box = document.getElementById("ai-evs");
    if (!plan.evses.length) { box.innerHTML = `<p class="ai-empty">${L("Plug in a vehicle on Chargers & Control to see its plan.", "Planı görmek için Şarj & Kontrol sayfasında bir araç takın.")}</p>`; return; }
    box.innerHTML = plan.evses.map((e, i) => {
      const fin = e.finish_min === null ? "—" : hhmm(plan.now_hour + e.finish_min / 60);
      const badge = e.feasible ? `<span class="ai-badge ok">${L("target reachable", "hedefe ulaşılır")}</span>` : `<span class="ai-badge bad">${L("short by", "eksik")} ${e.shortfall_kwh.toFixed(1)} kWh</span>`;
      return `<div class="ai-ev" style="--ev:${COLORS[i % 4]}">
        <div class="ai-ev-top"><strong>${esc(e.evse_id.toUpperCase())}</strong>${badge}</div>
        <div class="ai-ev-soc">${e.soc_pct.toFixed(0)}% → <b>${e.final_soc_pct.toFixed(0)}%</b> <span>(${L("target", "hedef")} ${e.target_soc_pct.toFixed(0)}%)</span></div>
        <div class="ai-ev-meta"><span>${L("Departs in", "Kalkış")} ${dur(e.departure_minutes)}</span><span>${L("Done by", "Bitiş")} ${fin}</span><span>${L("Now", "Şimdi")} ${e.now_current_a.toFixed(0)} A</span></div>
        <div class="ai-ev-cost">${e.planned_cost_tl.toFixed(2)} TL <span>${L("vs", "karşı")} ${e.asap_cost_tl.toFixed(2)} TL</span><em>−${e.savings_tl.toFixed(2)} TL</em></div></div>`;
    }).join("");
  }

  function renderModel() {
    const el = document.getElementById("ai-model");
    if (!modelCard) { el.textContent = "—"; return; }
    const v = modelCard.validation, hs = v.horizons_h, rows = [["persistence", L("Persistence (hold last value)", "Kalıcılık (son değer)")], ["ridge", L("Ridge (time-of-day only)", "Ridge (yalnız saat)")], ["hybrid", L("Hybrid (ridge + live correction)", "Hibrit (ridge + canlı düzeltme)")]];
    const head = hs.map((h) => `<th>+${h} h</th>`).join("");
    const body = rows.map(([k, name]) => `<tr class="${k === "hybrid" ? "best" : ""}"><td>${name}</td>${hs.map((h) => `<td>${v.mae_a[k][String(h)].toFixed(1)}</td>`).join("")}<td><b>${v.mae_overall_a[k].toFixed(1)}</b></td></tr>`).join("");
    el.innerHTML = `<table class="ai-table"><thead><tr><th>${L("MAE (A)", "MAE (A)")}</th>${head}<th>${L("overall", "genel")}</th></tr></thead><tbody>${body}</tbody></table>
      <p class="ai-note">${L("Leave-one-dataset-out on", "Bir veri seti dışarıda bırakılarak doğrulama:")} ${modelCard.training.samples} ${L("hourly samples from 3 real datasets. The data set is small, so read these numbers as indicative, not as a production benchmark.", "saatlik örnek, 3 gerçek veri setinden. Veri seti küçüktür; sayılar üretim kıyaslaması değil, gösterge niteliğindedir.")}</p>`;
  }

  function renderChart(plan) {
    const canvas = document.getElementById("aiPlanChart");
    if (!canvas || typeof Chart === "undefined") return;
    const labels = plan.slots.map((s) => hhmm(s.hour));
    const bars = Object.keys(plan.series_a).map((id, i) => ({ type: "bar", label: id.toUpperCase(), data: plan.series_a[id], backgroundColor: COLORS[i % 4], stack: "ev", yAxisID: "y", order: 2 }));
    const lines = [
      { type: "line", label: L("Net base load (A)", "Net baz yük (A)"), data: plan.slots.map((s) => s.net_base_a), borderColor: "#64748b", backgroundColor: "rgba(100,116,139,.12)", fill: true, pointRadius: 0, tension: 0.3, yAxisID: "y", order: 1 },
      { type: "line", label: L("Headroom for EVs (A)", "EV için boşluk (A)"), data: plan.slots.map((s) => s.limit_for_ev_a), borderColor: "#dc2626", borderDash: [6, 4], pointRadius: 0, tension: 0.3, yAxisID: "y", order: 1 },
      { type: "line", label: L("Tariff (TL/kWh)", "Tarife (TL/kWh)"), data: plan.slots.map((s) => s.price_tl), borderColor: "#f59e0b", stepped: true, pointRadius: 0, yAxisID: "y2", order: 1 },
    ];
    const data = { labels, datasets: [...bars, ...lines] };
    if (chart) { chart.data = data; chart.update("none"); return; }
    chart = new Chart(canvas, {
      data, options: {
        responsive: true, maintainAspectRatio: false, animation: { duration: 400 }, interaction: { mode: "index", intersect: false },
        scales: {
          x: { stacked: true, ticks: { maxTicksLimit: 12, font: { size: 10 } }, grid: { display: false } },
          y: { stacked: true, beginAtZero: true, title: { display: true, text: "A", font: { size: 10 } }, ticks: { font: { size: 10 } } },
          y2: { position: "right", beginAtZero: true, grid: { drawOnChartArea: false }, title: { display: true, text: "TL/kWh", font: { size: 10 } }, ticks: { font: { size: 10 } } },
        },
        plugins: { legend: { labels: { boxWidth: 10, font: { size: 10 } } } },
      },
    });
  }

  async function applyPlan() {
    const btn = document.getElementById("btn-ai-apply");
    const badge = document.getElementById("ai-advisory");
    if (btn) btn.disabled = true;
    try {
      const headers = typeof authHeaders === "function" ? authHeaders() : {};
      const res = await fetch(`/api/ai/apply?window=${encodeURIComponent(parkWindow)}`, { method: "POST", headers });
      const data = await res.json();
      if (data.applied) {
        const msg = L(`Applied AI plan to ${data.evses_updated.length} EVSE(s)`, `Yapay zekâ planı ${data.evses_updated.length} EVSE'ye uygulandı`);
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
      const plan = await (await fetch(`/api/ai/plan?window=${encodeURIComponent(parkWindow)}`)).json();
      renderStats(plan); renderEvs(plan); renderModel(); renderChart(plan);
      if (chart) chart.resize();
    } catch (err) { console.warn("AI planner refresh failed", err); }
  }
  const startTimer = () => { stopTimer(); timer = setInterval(refresh, 6000); };
  const stopTimer = () => { if (timer) clearInterval(timer); timer = null; };

  build();
})();
