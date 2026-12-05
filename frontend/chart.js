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
      legend: { labels: { color: "#cbd5e1", boxWidth: 14, font: { size: 11 } } },
    },
  },
});

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const btn = document.getElementById("btn-theme");
  if (btn) btn.innerHTML = theme === "light" ? "&#9790; Dark" : "&#9728; Light";
  const gridColor = theme === "light" ? "#e2e8f0" : "#1e293b";
  const tickColor = theme === "light" ? "#475569" : "#94a3b8";
  feederChart.options.scales.x.grid.color = gridColor;
  feederChart.options.scales.y.grid.color = gridColor;
  feederChart.options.scales.x.ticks.color = tickColor;
  feederChart.options.scales.y.ticks.color = tickColor;
  feederChart.options.plugins.legend.labels.color = tickColor;
  feederChart.update("none");
}

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  const next = current === "light" ? "dark" : "light";
  localStorage.setItem("gridbalance-theme", next);
  applyTheme(next);
}
