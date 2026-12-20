const MAX_POINTS = 35;
const labels = [];
const managedSeries = [];
const unmanagedSeries = [];
const baseSeries = [];
const limitSeries = [];

const ctx = document.getElementById("feederChart").getContext("2d");
const managedGrad = ctx.createLinearGradient(0, 0, 0, 340);
managedGrad.addColorStop(0, "rgba(13, 148, 136, 0.24)");
managedGrad.addColorStop(1, "rgba(13, 148, 136, 0.01)");
const feederChart = new Chart(ctx, {
  type: "line",
  data: {
    labels,
    datasets: [
      {
        label: "Breaker Limit (100 A)",
        data: limitSeries,
        borderColor: "#ef4444",
        borderDash: [6, 4],
        borderWidth: 2,
        pointRadius: 0,
      },
      {
        label: "Unmanaged (No LB)",
        data: unmanagedSeries,
        borderColor: "#f97316",
        borderDash: [5, 5],
        borderWidth: 2,
        pointRadius: 0,
        tension: 0.2,
      },
      {
        label: "GridBalance-IoT Total",
        data: managedSeries,
        borderColor: "#0d9488",
        backgroundColor: managedGrad,
        borderWidth: 2.8,
        fill: true,
        pointRadius: 2.5,
        pointHoverRadius: 5,
        tension: 0.24,
      },
      {
        label: "Building Base Load",
        data: baseSeries,
        borderColor: "#64748b",
        backgroundColor: "rgba(100, 116, 139, 0.14)",
        borderWidth: 1.5,
        fill: true,
        pointRadius: 0,
        tension: 0.24,
      },
    ],
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 250 },
    interaction: { mode: "index", intersect: false },
    scales: {
      x: { ticks: { color: "#475569", maxTicksLimit: 8 }, grid: { color: "rgba(15, 23, 42, 0.06)" } },
      y: { min: 0, max: 170, ticks: { color: "#475569" }, grid: { color: "rgba(15, 23, 42, 0.06)" } },
    },
    plugins: {
      legend: { labels: { color: "#334155", boxWidth: 14, font: { size: 11, weight: "600" } } },
      tooltip: { backgroundColor: "#0b1324", titleFont: { family: "Space Grotesk" }, bodyFont: { family: "JetBrains Mono" }, padding: 10, cornerRadius: 8 },
    },
  },
});

function applyTheme() {
  document.documentElement.setAttribute("data-theme", "light");
  localStorage.setItem("gridbalance-theme", "light");
  const gridColor = "#e2e8f0";
  const tickColor = "#475569";
  feederChart.options.scales.x.grid.color = gridColor;
  feederChart.options.scales.y.grid.color = gridColor;
  feederChart.options.scales.x.ticks.color = tickColor;
  feederChart.options.scales.y.ticks.color = tickColor;
  feederChart.options.plugins.legend.labels.color = tickColor;
  feederChart.update("none");
  if (typeof evseBarChart !== "undefined" && evseBarChart) {
    evseBarChart.options.scales.x.grid.color = gridColor;
    evseBarChart.options.scales.y.grid.color = gridColor;
    evseBarChart.options.scales.x.ticks.color = tickColor;
    evseBarChart.options.scales.y.ticks.color = tickColor;
    evseBarChart.options.plugins.legend.labels.color = tickColor;
    evseBarChart.update("none");
  }
}

const barCanvas = document.getElementById("evseBarChart");
const evseBarChart = barCanvas
  ? new Chart(barCanvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: ["EVSE-1", "EVSE-2", "EVSE-3", "EVSE-4"],
        datasets: [
          { label: "Actual (A)", data: [0, 0, 0, 0], backgroundColor: "#0d9488", borderRadius: 6, maxBarThickness: 38, categoryPercentage: 0.55 },
          { label: "OCPP Cap (A)", data: [32, 32, 32, 32], backgroundColor: "rgba(2, 132, 199, 0.25)", borderRadius: 6, maxBarThickness: 38, categoryPercentage: 0.55 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 350 },
        scales: {
          x: { ticks: { color: "#475569" }, grid: { color: "#e2e8f0" } },
          y: { min: 0, max: 35, ticks: { color: "#475569" }, grid: { color: "#e2e8f0" } },
        },
        plugins: { legend: { labels: { color: "#475569", boxWidth: 12, font: { size: 11 } } } },
      },
    })
  : null;

function updateEvseBarChart(evses) {
  if (!evseBarChart) return;
  evseBarChart.data.datasets[0].data = (evses || []).map((e) => Number(e && e.current_a) || 0);
  evseBarChart.data.datasets[1].data = (evses || []).map((e) => Number(e && e.allocated_limit_a) || 0);
  evseBarChart.update();
}

function toggleTheme() {
  applyTheme("light");
}

const pEvEl = document.getElementById("portalEvChart");
const portalEvChart = pEvEl
  ? new Chart(pEvEl.getContext("2d"), {
      type: "bar",
      data: {
        labels: ["EVSE-1", "EVSE-2", "EVSE-3", "EVSE-4"],
        datasets: [
          { label: "Live (A)", data: [0, 0, 0, 0], backgroundColor: "#0d9488", borderRadius: 5 },
          { label: "SoC %", data: [0, 0, 0, 0], backgroundColor: "rgba(2, 132, 199, 0.28)", borderRadius: 5 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 250 },
        scales: { x: { ticks: { font: { size: 10 }, color: "#475569" }, grid: { display: false } }, y: { min: 0, max: 100, ticks: { font: { size: 10 }, color: "#64748b", stepSize: 50 }, grid: { color: "#e2e8f0" } } },
        plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 10 }, color: "#475569", padding: 6 } } },
      },
    })
  : null;

const pDerEl = document.getElementById("portalDerChart");
const portalDerChart = pDerEl
  ? new Chart(pDerEl.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: ["Net Base (A)", "EV Load (A)", "Solar+BESS (A)", "EV Free (A)"],
        datasets: [{ data: [45, 50, 0, 4], backgroundColor: ["#64748b", "#0d9488", "#f59e0b", "#cbd5e1"], borderWidth: 0 }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "60%",
        animation: { duration: 250 },
        plugins: { legend: { position: "right", labels: { boxWidth: 10, font: { size: 10 }, color: "#475569", padding: 6 } } },
      },
    })
  : null;

const pAuditEl = document.getElementById("portalAuditChart");
const portalAuditChart = pAuditEl
  ? new Chart(pAuditEl.getContext("2d"), {
      type: "bar",
      data: {
        labels: ["Unmanaged", "GridBalance"],
        datasets: [{ label: "Feeder Load (kW)", data: [95, 65], backgroundColor: ["#f97316", "#0d9488"], borderRadius: 6 }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 250 },
        scales: { x: { min: 0, suggestedMax: 120, ticks: { font: { size: 10 }, color: "#64748b", callback: (v) => `${v} kW` }, grid: { color: "#e2e8f0" } }, y: { ticks: { font: { size: 10 }, color: "#475569" }, grid: { display: false } } },
        plugins: { legend: { display: false } },
      },
    })
  : null;

const chMixEl = document.getElementById("chargersMixChart");
const chargersMixChart = chMixEl
  ? new Chart(chMixEl.getContext("2d"), {
      type: "bar",
      data: {
        labels: ["L1 Phase", "L2 Phase", "L3 Phase", "Safe Cap"],
        datasets: [{ label: "Phase Current (A)", data: [45, 45, 45, 99], backgroundColor: ["#0d9488", "#0284c7", "#6366f1", "rgba(220,38,38,0.22)"], borderRadius: 6, maxBarThickness: 36 }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 250 },
        scales: { x: { min: 0, max: 105, ticks: { color: "#475569", font: { size: 10 } }, grid: { color: "#e2e8f0" } }, y: { ticks: { color: "#475569", font: { size: 11 } }, grid: { display: false } } },
        plugins: { legend: { display: false } },
      },
    })
  : null;

const auditCostEl = document.getElementById("auditCostChart");
const auditCostLabels = [];
const auditCostSavedSeries = [];
const auditEnergySeries = [];
const auditCostChart = auditCostEl
  ? new Chart(auditCostEl.getContext("2d"), {
      type: "line",
      data: {
        labels: auditCostLabels,
        datasets: [
          { label: "Peak Savings (TL)", data: auditCostSavedSeries, borderColor: "#0d9488", backgroundColor: "rgba(13,148,136,0.14)", fill: true, tension: 0.3, borderWidth: 2, pointRadius: 1.5 },
          { label: "Delivered (kWh)", data: auditEnergySeries, borderColor: "#0284c7", borderDash: [4, 3], tension: 0.3, borderWidth: 2, pointRadius: 1.5 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 250 },
        scales: { x: { ticks: { font: { size: 9 }, color: "#64748b", maxTicksLimit: 5 }, grid: { display: false } }, y: { min: 0, ticks: { font: { size: 10 }, color: "#64748b" }, grid: { color: "#e2e8f0" } } },
        plugins: { legend: { labels: { boxWidth: 10, font: { size: 10 }, color: "#475569" } } },
      },
    })
  : null;

const auditShareEl = document.getElementById("auditEvseShareChart");
const auditEvseShareChart = auditShareEl
  ? new Chart(auditShareEl.getContext("2d"), {
      type: "bar",
      data: {
        labels: ["EVSE-1", "EVSE-2", "EVSE-3", "EVSE-4"],
        datasets: [
          { label: "Power (kW)", data: [14, 12, 10, 0], backgroundColor: ["#0d9488", "#0284c7", "#6366f1", "#94a3b8"], borderRadius: 6, maxBarThickness: 36 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 250 },
        scales: { x: { ticks: { font: { size: 10 }, color: "#475569" }, grid: { display: false } }, y: { min: 0, suggestedMax: 24, ticks: { font: { size: 10 }, color: "#64748b" }, grid: { color: "#e2e8f0" } } },
        plugins: { legend: { labels: { boxWidth: 10, font: { size: 10 }, color: "#475569" } } },
      },
    })
  : null;

function updatePortalCharts(snap) {
  if (auditCostChart) {
    const ts = new Date(snap.timestamp || Date.now()).toLocaleTimeString();
    auditCostLabels.push(ts);
    auditCostSavedSeries.push(Number((snap.estimated_cost_saved_tl || 0).toFixed(2)));
    auditEnergySeries.push(Number((snap.total_energy_kwh || 0).toFixed(3)));
    if (auditCostLabels.length > 24) { auditCostLabels.shift(); auditCostSavedSeries.shift(); auditEnergySeries.shift(); }
    auditCostChart.update("none");
  }
  if (auditEvseShareChart && snap.evses) {
    auditEvseShareChart.data.datasets[0].data = (snap.evses || []).map((e) => Number((e && e.power_kw) || 0).toFixed(2));
    auditEvseShareChart.update("none");
  }
  if (chargersMixChart && snap.phase_loads_a) {
    const eff = snap.effective_feeder_limit_a || snap.feeder_limit_a || 100;
    chargersMixChart.options.scales.x.max = Math.max(105, Math.ceil((eff * 1.06) / 5) * 5);
    const pl = (snap.phase_loads_a && typeof snap.phase_loads_a === "object") ? snap.phase_loads_a : {};
    chargersMixChart.data.datasets[0].data = [
      Number((pl.L1 || 0).toFixed(1)),
      Number((pl.L2 || 0).toFixed(1)),
      Number((pl.L3 || 0).toFixed(1)),
      Number(eff.toFixed(1)),
    ];
    chargersMixChart.update("none");
  }
  if (portalEvChart && snap.evses) {
    portalEvChart.data.datasets[0].data = (snap.evses || []).map((e) => Number(((e && e.current_a) || 0).toFixed(1)));
    portalEvChart.data.datasets[1].data = (snap.evses || []).map((e) => Number(((e && e.soc_pct) || 0).toFixed(1)));
    portalEvChart.update("none");
  }
  if (portalDerChart) {
    const netBase = snap.net_base_load_a ?? snap.base_load_a;
    const derA = (snap.solar_generation_a || 0) + (snap.bess_discharge_a || 0);
    const evA = snap.managed_ev_load_a || 0;
    const freeA = Math.max(0, (snap.effective_feeder_limit_a || 100) - netBase - evA);
    portalDerChart.data.datasets[0].data = [Number(netBase.toFixed(1)), Number(evA.toFixed(1)), Number(derA.toFixed(1)), Number(freeA.toFixed(1))];
    portalDerChart.update("none");
  }
  if (portalAuditChart) {
    const unKw = snap.unmanaged_power_kw || 0;
    const mKw = snap.managed_power_kw || 0;
    portalAuditChart.options.scales.x.suggestedMax = Math.max(120, Math.ceil((Math.max(unKw, mKw, 10) * 1.15) / 20) * 20);
    portalAuditChart.data.datasets[0].data = [Number(unKw.toFixed(1)), Number(mKw.toFixed(1))];
    portalAuditChart.update("none");
  }
}

function syncChartLang(lang) {
  const isTr = lang === "tr";
  if (feederChart) {
    const lim = Math.round(window._lastFeederLimitA || 100);
    feederChart.data.datasets[0].label = isTr ? `Şalter Sınırı (${lim} A)` : `Breaker Limit (${lim} A)`;
    feederChart.data.datasets[1].label = isTr ? "Yönetimsiz Yük" : "Unmanaged (No LB)";
    feederChart.data.datasets[2].label = isTr ? "GridBalance-IoT Toplam" : "GridBalance-IoT Total";
    feederChart.data.datasets[3].label = isTr ? "Bina Baz Yükü" : "Building Base Load";
    feederChart.update("none");
  }
  if (evseBarChart) {
    evseBarChart.data.datasets[0].label = isTr ? "Gerçekleşen (A)" : "Actual (A)";
    evseBarChart.data.datasets[1].label = isTr ? "OCPP Limiti (A)" : "OCPP Cap (A)";
    evseBarChart.update("none");
  }
  if (portalEvChart) {
    portalEvChart.data.datasets[0].label = isTr ? "Canlı (A)" : "Live (A)";
    portalEvChart.data.datasets[1].label = "SoC %";
    portalEvChart.update("none");
  }
  if (portalDerChart) {
    portalDerChart.data.labels = isTr
      ? ["Net Baz (A)", "EV Yükü (A)", "Solar+BESS (A)", "Boş EV (A)"]
      : ["Net Base (A)", "EV Load (A)", "Solar+BESS (A)", "EV Free (A)"];
    portalDerChart.update("none");
  }
  if (portalAuditChart) {
    portalAuditChart.data.labels = isTr ? ["Yönetimsiz", "GridBalance"] : ["Unmanaged", "GridBalance"];
    portalAuditChart.data.datasets[0].label = isTr ? "Besleyici Yükü (kW)" : "Feeder Load (kW)";
    portalAuditChart.update("none");
  }
  if (chargersMixChart) {
    chargersMixChart.data.labels = isTr ? ["L1 Fazı", "L2 Fazı", "L3 Fazı", "Güvenli Sınır"] : ["L1 Phase", "L2 Phase", "L3 Phase", "Safe Cap"];
    chargersMixChart.data.datasets[0].label = isTr ? "Faz Akımı (A)" : "Phase Current (A)";
    chargersMixChart.update("none");
  }
  if (auditCostChart) {
    auditCostChart.data.datasets[0].label = isTr ? "Pik Tasarruf (TL)" : "Peak Savings (TL)";
    auditCostChart.data.datasets[1].label = isTr ? "Aktarılan (kWh)" : "Delivered (kWh)";
    auditCostChart.update("none");
  }
  if (auditEvseShareChart) {
    auditEvseShareChart.data.datasets[0].label = isTr ? "Güç (kW)" : "Power (kW)";
    auditEvseShareChart.update("none");
  }
}

window._syncChartLabels = syncChartLang;
applyTheme("light");
if (typeof currentLang === "function") syncChartLang(currentLang());
