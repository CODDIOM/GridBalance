const MAX_POINTS = 35;
const labels = [];
const managedSeries = [];
const unmanagedSeries = [];
const baseSeries = [];
const limitSeries = [];

const ctx = document.getElementById("feederChart").getContext("2d");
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
        borderColor: "#14b8a6",
        backgroundColor: "rgba(20, 184, 166, 0.12)",
        borderWidth: 2.5,
        fill: false,
        pointRadius: 2,
        tension: 0.2,
      },
      {
        label: "Building Base Load",
        data: baseSeries,
        borderColor: "#64748b",
        backgroundColor: "rgba(100, 116, 139, 0.2)",
        borderWidth: 1.5,
        fill: true,
        pointRadius: 0,
        tension: 0.2,
      },
    ],
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 250 },
    scales: {
      x: { ticks: { color: "#94a3b8", maxTicksLimit: 8 }, grid: { color: "#1e293b" } },
      y: { min: 0, max: 170, ticks: { color: "#94a3b8" }, grid: { color: "#1e293b" } },
    },
    plugins: {
      legend: { labels: { color: "#475569", boxWidth: 14, font: { size: 11 } } },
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
          { label: "Actual (A)", data: [0, 0, 0, 0], backgroundColor: "#0d9488", borderRadius: 6 },
          { label: "OCPP Cap (A)", data: [32, 32, 32, 32], backgroundColor: "rgba(2, 132, 199, 0.25)", borderRadius: 6 },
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
  evseBarChart.data.datasets[0].data = evses.map((e) => e.current_a);
  evseBarChart.data.datasets[1].data = evses.map((e) => e.allocated_limit_a);
  evseBarChart.update();
}

function toggleTheme() {
  applyTheme("light");
}

applyTheme("light");
