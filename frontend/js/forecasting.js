// POWERFLOW Forecasting & Machine Learning Visualizations

const MODEL_LABELS = {
  naive_persistence: "Naive Persistence",
  linear_regression: "Linear Regression",
  random_forest: "Random Forest",
};

function renderActualVsPredictedChart(series) {
  const labels = series.map((r) => formatShortLabel(r.timestamp, "hourly"));
  upsertChart("actualVsPredictedChart", {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Actual Power (kW)",
          data: series.map((r) => r.actual_power),
          borderColor: "#f8fafc",
          borderWidth: 2.2,
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "Random Forest",
          data: series.map((r) => r.random_forest),
          borderColor: "#22d3ee",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "Linear Regression",
          data: series.map((r) => r.linear_regression),
          borderColor: "#3b82f6",
          borderWidth: 1.6,
          borderDash: [5, 3],
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "Naive Persistence",
          data: series.map((r) => r.naive_persistence),
          borderColor: "#f59e0b",
          borderWidth: 1.4,
          borderDash: [2, 3],
          pointRadius: 0,
          tension: 0.2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { ticks: { maxTicksLimit: 10 } },
        y: { title: { display: true, text: "Global Active Power (kW)" }, beginAtZero: true },
      },
    },
  });
}

function renderMetricsComparison(models) {
  upsertChart("metricsChart", {
    type: "bar",
    data: {
      labels: models.map((m) => MODEL_LABELS[m.model_name] || m.model_name),
      datasets: [
        {
          label: "MAE (kW)",
          data: models.map((m) => m.mae),
          backgroundColor: "#22d3ee",
          borderRadius: 6,
        },
        {
          label: "RMSE (kW)",
          data: models.map((m) => m.rmse),
          backgroundColor: "#3b82f6",
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: { title: { display: true, text: "Error (kW)" }, beginAtZero: true },
      },
    },
  });

  const tbody = document.getElementById("metrics-table-body");
  if (!tbody) return;
  tbody.innerHTML = models
    .map(
      (m) => `
      <tr>
        <td>${MODEL_LABELS[m.model_name] || m.model_name}</td>
        <td>${m.mae.toFixed(4)}</td>
        <td>${m.rmse.toFixed(4)}</td>
        <td>${m.train_rows.toLocaleString()} / ${m.test_rows.toLocaleString()}</td>
        <td>${m.is_best ? '<span class="pf-badge-best">Best RMSE</span>' : "Evaluated"}</td>
      </tr>
    `
    )
    .join("");
}

function renderFutureForecastChart(recentHistory, forecastPoints, modelName) {
  const historyLabels = recentHistory.map((r) => formatShortLabel(r.timestamp, "hourly"));
  const forecastLabels = forecastPoints.map((r) => formatShortLabel(r.timestamp, "hourly"));
  const allLabels = [...historyLabels, ...forecastLabels];

  const historySeries = [
    ...recentHistory.map((r) => r.global_active_power),
    ...forecastPoints.map(() => null),
  ];

  const bridgePadding = recentHistory.slice(0, -1).map(() => null);
  const lastObs = recentHistory.length ? recentHistory[recentHistory.length - 1].global_active_power : null;
  const forecastSeries = [
    ...bridgePadding,
    ...(lastObs !== null ? [lastObs] : []),
    ...forecastPoints.map((r) => r.predicted_power),
  ];

  upsertChart("futureForecastChart", {
    type: "line",
    data: {
      labels: allLabels,
      datasets: [
        {
          label: "Recent Observed (kW)",
          data: historySeries,
          borderColor: "#f8fafc",
          borderWidth: 2,
          pointRadius: 2,
          tension: 0.25,
        },
        {
          label: `${MODEL_LABELS[modelName] || modelName} Forecast (kW)`,
          data: forecastSeries,
          borderColor: "#22d3ee",
          backgroundColor: "rgba(34, 211, 238, 0.16)",
          borderWidth: 2.5,
          borderDash: [5, 4],
          pointRadius: 3,
          fill: true,
          tension: 0.25,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { ticks: { maxTicksLimit: 10 } },
        y: { title: { display: true, text: "Power (kW)" }, beginAtZero: true },
      },
    },
  });

  const callout = document.getElementById("forecast-callout");
  if (callout && forecastPoints.length > 0) {
    const first = forecastPoints[0];
    callout.innerHTML = `Next-hour (${formatShortLabel(first.timestamp, "hourly")}) predicted load using <strong>${MODEL_LABELS[modelName] || modelName}</strong>: <strong>${first.predicted_power.toFixed(4)} kW</strong>`;
  }
}
