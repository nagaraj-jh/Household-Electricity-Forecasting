// POWERFLOW Chart.js Dark Obsidian Theme & Analytics Visualizations

if (typeof Chart !== "undefined") {
  Chart.defaults.color = "#94a3b8";
  Chart.defaults.borderColor = "rgba(148, 163, 184, 0.1)";
  Chart.defaults.font.family = '"Plus Jakarta Sans", system-ui, sans-serif';
  Chart.defaults.plugins.tooltip.backgroundColor = "rgba(5, 11, 22, 0.94)";
  Chart.defaults.plugins.tooltip.borderColor = "rgba(34, 211, 238, 0.35)";
  Chart.defaults.plugins.tooltip.borderWidth = 1;
  Chart.defaults.plugins.tooltip.titleColor = "#f8fafc";
  Chart.defaults.plugins.tooltip.bodyColor = "#cbd5e1";
  Chart.defaults.plugins.legend.labels.color = "#cbd5e1";
}

const chartInstances = {};

function upsertChart(canvasId, config) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return null;

  if (chartInstances[canvasId]) {
    chartInstances[canvasId].destroy();
  }
  chartInstances[canvasId] = new Chart(ctx, config);
  return chartInstances[canvasId];
}

function formatShortLabel(isoString, granularity) {
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  if (granularity === "monthly") {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  }
  if (granularity === "hourly") {
    return `${String(d.getMonth() + 1).padStart(2, "0")}/${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:00`;
  }
  return d.toISOString().slice(0, 10);
}

function renderTrendChart(rows, granularity) {
  const labels = rows.map((r) => formatShortLabel(r.period, granularity));

  upsertChart("trendChart", {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Average Power (kW)",
          data: rows.map((r) => r.avg_power_kw),
          borderColor: "#22d3ee",
          backgroundColor: "rgba(34, 211, 238, 0.14)",
          borderWidth: 2,
          pointRadius: rows.length > 180 ? 0 : 2,
          fill: true,
          tension: 0.25,
        },
        {
          label: "Peak Power (kW)",
          data: rows.map((r) => r.peak_power_kw),
          borderColor: "#f59e0b",
          borderWidth: 1.5,
          borderDash: [4, 4],
          pointRadius: 0,
          fill: false,
          tension: 0.2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { ticks: { maxTicksLimit: 12 } },
        y: { title: { display: true, text: "Power (kW)" }, beginAtZero: true },
      },
    },
  });
}

function renderMonthlyChart(monthlyRows) {
  upsertChart("monthlyChart", {
    type: "bar",
    data: {
      labels: monthlyRows.map((r) => r.period),
      datasets: [
        {
          label: "Total Energy (kWh)",
          data: monthlyRows.map((r) => r.total_energy_kwh),
          backgroundColor: "rgba(59, 130, 246, 0.72)",
          borderRadius: 4,
          yAxisID: "y",
        },
        {
          label: "Peak Hourly Load (kW)",
          data: monthlyRows.map((r) => r.peak_power_kw),
          type: "line",
          borderColor: "#22d3ee",
          backgroundColor: "#22d3ee",
          borderWidth: 2,
          pointRadius: 2,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { ticks: { maxTicksLimit: 12 } },
        y: { position: "left", title: { display: true, text: "Total kWh" }, beginAtZero: true },
        y1: {
          position: "right",
          title: { display: true, text: "Peak kW" },
          grid: { drawOnChartArea: false },
          beginAtZero: true,
        },
      },
    },
  });
}

function renderDiurnalChart(diurnalRows) {
  upsertChart("diurnalChart", {
    type: "line",
    data: {
      labels: diurnalRows.map((r) => `${String(r.hour).padStart(2, "0")}:00`),
      datasets: [
        {
          label: "Weekday Avg (kW)",
          data: diurnalRows.map((r) => r.weekday_kw),
          borderColor: "#22d3ee",
          backgroundColor: "rgba(34, 211, 238, 0.12)",
          borderWidth: 2.5,
          tension: 0.32,
          fill: true,
        },
        {
          label: "Weekend Avg (kW)",
          data: diurnalRows.map((r) => r.weekend_kw),
          borderColor: "#10b981",
          backgroundColor: "rgba(16, 185, 129, 0.1)",
          borderWidth: 2.5,
          tension: 0.32,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        y: { title: { display: true, text: "Power (kW)" }, beginAtZero: true },
      },
    },
  });
}

function renderDowChart(dowRows) {
  upsertChart("dowChart", {
    type: "bar",
    data: {
      labels: dowRows.map((r) => r.day),
      datasets: [
        {
          label: "Avg Power (kW)",
          data: dowRows.map((r) => r.avg_power_kw),
          backgroundColor: [
            "rgba(59, 130, 246, 0.8)",
            "rgba(59, 130, 246, 0.8)",
            "rgba(59, 130, 246, 0.8)",
            "rgba(59, 130, 246, 0.8)",
            "rgba(59, 130, 246, 0.8)",
            "rgba(34, 211, 238, 0.85)",
            "rgba(34, 211, 238, 0.85)",
          ],
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        y: { title: { display: true, text: "Avg Power (kW)" }, beginAtZero: true },
      },
    },
  });
}

function renderSubMeteringChart(sub) {
  upsertChart("subMeteringChart", {
    type: "doughnut",
    data: {
      labels: [
        "Kitchen (Sub 1)",
        "Laundry (Sub 2)",
        "HVAC & Water Heater (Sub 3)",
        "Other Un-metered Appliances",
      ],
      datasets: [
        {
          data: [
            sub.kitchen_kwh,
            sub.laundry_kwh,
            sub.hvac_water_heater_kwh,
            sub.other_kwh,
          ],
          backgroundColor: ["#f59e0b", "#a78bfa", "#10b981", "#22d3ee"],
          borderWidth: 2,
          borderColor: "#050b16",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "bottom" },
      },
    },
  });
}
