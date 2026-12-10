// POWERFLOW Dashboard Orchestrator: Navigation, API Health, Analytics & Forecasting

const API_BASE_URL = "http://127.0.0.1:5000";

let currentGranularity = "daily";
let currentTestLimit = 168;
let cachedAnalytics = null;
let cachedRecentHistory = [];

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = (response.headers.get("content-type") || "").toLowerCase();
  const rawText = await response.text();
  const trimmed = rawText.trimStart();
  const looksLikeHtml = trimmed.startsWith("<");

  if (!response.ok) {
    let serverMessage = "";
    if (contentType.includes("application/json") && !looksLikeHtml) {
      try {
        const errPayload = JSON.parse(rawText);
        serverMessage = errPayload.error || errPayload.message || "";
      } catch {
        // Ignore malformed JSON in error body
      }
    }
    const detail =
      serverMessage ||
      (looksLikeHtml
        ? `received HTML page instead of JSON (check API URL: ${url})`
        : rawText.slice(0, 140));
    throw new Error(`HTTP ${response.status} from ${url}${detail ? ` — ${detail}` : ""}`);
  }

  if (!contentType.includes("application/json") || looksLikeHtml) {
    throw new Error(
      `Expected JSON from ${url}, but received ${contentType || "non-JSON response"}${looksLikeHtml ? " (HTML detected — verify Flask API URL)" : ""}`
    );
  }

  try {
    return JSON.parse(rawText);
  } catch (parseErr) {
    throw new Error(`Invalid JSON returned by ${url}: ${parseErr.message}`);
  }
}

function showError(message) {
  const banner = document.getElementById("error-banner");
  if (!banner) return;
  banner.textContent = message;
  banner.classList.remove("hidden");
}

function clearError() {
  const banner = document.getElementById("error-banner");
  if (!banner) return;
  banner.textContent = "";
  banner.classList.add("hidden");
}

function updateNavOnScroll() {
  const nav = document.getElementById("pf-nav");
  if (nav) nav.classList.toggle("is-scrolled", window.scrollY > 24);
}

function initNavigation() {
  const navLinks = document.getElementById("pf-nav-links");
  const menuToggle = document.getElementById("pf-menu-toggle");

  if (menuToggle && navLinks) {
    menuToggle.addEventListener("click", () => {
      const isOpen = navLinks.classList.toggle("is-open");
      menuToggle.setAttribute("aria-expanded", String(isOpen));
    });

    navLinks.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        navLinks.classList.remove("is-open");
        menuToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  if (navLinks && "IntersectionObserver" in window) {
    const links = Array.from(navLinks.querySelectorAll("a[href^='#']"));
    const sections = links.map((a) => document.querySelector(a.getAttribute("href"))).filter(Boolean);
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const id = `#${entry.target.id}`;
          links.forEach((a) => a.classList.toggle("is-active", a.getAttribute("href") === id));
        });
      },
      { rootMargin: "-35% 0px -50% 0px" }
    );
    sections.forEach((sec) => observer.observe(sec));
  }
}

async function loadHealth() {
  const pill = document.getElementById("api-status-pill");
  const text = document.getElementById("api-status-text");
  try {
    const res = await fetchJson(`${API_BASE_URL}/api/health`);
    if (pill) pill.classList.add("is-online");
    if (text) text.textContent = res.dataset_present ? "API: ONLINE" : "API: NO DATA";
  } catch (err) {
    if (pill) pill.classList.remove("is-online");
    if (text) text.textContent = "API: OFFLINE";
    throw err;
  }
}

async function loadDashboardSummary() {
  const res = await fetchJson(`${API_BASE_URL}/api/dashboard`);
  const { dataset, best_model, next_hour_forecast } = res;

  document.getElementById("dataset-subtitle").textContent =
    `${dataset.source_file} | ${dataset.raw_rows.toLocaleString()} raw minute rows (${dataset.missing_or_invalid_rows.toLocaleString()} missing/invalid cleaned) -> ${dataset.hourly_rows.toLocaleString()} hourly intervals (${dataset.start_timestamp.slice(0, 10)} to ${dataset.end_timestamp.slice(0, 10)})`;

  document.getElementById("kpi-total-energy").textContent = `${res.total_consumption_kwh.toLocaleString()} kWh`;
  document.getElementById("kpi-row-counts").textContent = `${dataset.hourly_rows.toLocaleString()} hourly intervals`;

  document.getElementById("kpi-avg-power").textContent = `${res.average_consumption_kw.toFixed(3)} kW`;
  document.getElementById("kpi-avg-voltage").textContent = `Avg Voltage: ${res.average_voltage.toFixed(1)} V`;

  document.getElementById("kpi-peak-power").textContent = `${res.maximum_consumption_kw.toFixed(3)} kW`;
  document.getElementById("kpi-peak-time").textContent = `Peak Hour: ${formatShortLabel(res.peak_hour, "hourly")}`;

  if (next_hour_forecast && best_model) {
    document.getElementById("kpi-next-hour").textContent = `${next_hour_forecast.predicted_power.toFixed(3)} kW`;
    document.getElementById("kpi-best-model").textContent =
      `${MODEL_LABELS[best_model.model_name] || best_model.model_name} (MAE ${best_model.mae.toFixed(3)}, RMSE ${best_model.rmse.toFixed(3)})`;
    const modelSelect = document.getElementById("forecast-model");
    if (modelSelect) modelSelect.value = best_model.model_name;
  }
}

async function loadAnalyticsSection() {
  const res = await fetchJson(`${API_BASE_URL}/api/analytics`);
  cachedAnalytics = res;

  renderTrendChart(res[currentGranularity] || res.daily, currentGranularity);
  renderMonthlyChart(res.monthly);
  renderDiurnalChart(res.diurnal_profile);
  renderDowChart(res.day_of_week);
  renderSubMeteringChart(res.sub_metering);
}

async function loadForecastAndMetrics() {
  const [metricsRes, forecastRes] = await Promise.all([
    fetchJson(`${API_BASE_URL}/api/model-metrics`),
    fetchJson(`${API_BASE_URL}/api/forecast?test_limit=${currentTestLimit}&horizon=24`),
  ]);

  renderMetricsComparison(metricsRes.models);
  renderActualVsPredictedChart(forecastRes.actual_vs_predicted);
  cachedRecentHistory = forecastRes.recent_history || [];
  renderFutureForecastChart(
    cachedRecentHistory,
    forecastRes.predictions || [],
    forecastRes.model_name
  );
}

async function runCustomForecast(event) {
  event.preventDefault();
  const btn = document.getElementById("run-forecast-btn");
  const modelName = document.getElementById("forecast-model").value;
  const horizon = Number(document.getElementById("forecast-horizon").value);

  btn.disabled = true;
  btn.textContent = "Forecasting...";
  clearError();

  try {
    const res = await fetchJson(`${API_BASE_URL}/api/forecast`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: modelName, horizon, test_limit: currentTestLimit }),
    });
    cachedRecentHistory = res.recent_history || cachedRecentHistory;
    renderFutureForecastChart(cachedRecentHistory, res.predictions || [], modelName);
  } catch (err) {
    showError(`Forecast request failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Forecast";
  }
}

function bindControls() {
  document.querySelectorAll("[data-granularity]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll("[data-granularity]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentGranularity = btn.dataset.granularity;

      try {
        if (cachedAnalytics && cachedAnalytics[currentGranularity]) {
          renderTrendChart(cachedAnalytics[currentGranularity], currentGranularity);
        } else {
          const res = await fetchJson(`${API_BASE_URL}/api/analytics?granularity=${currentGranularity}`);
          renderTrendChart(res.data, currentGranularity);
        }
      } catch (err) {
        showError(err.message);
      }
    });
  });

  document.querySelectorAll("[data-test-limit]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll("[data-test-limit]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentTestLimit = Number(btn.dataset.testLimit);
      try {
        const res = await fetchJson(`${API_BASE_URL}/api/forecast?test_limit=${currentTestLimit}&horizon=24`);
        renderActualVsPredictedChart(res.actual_vs_predicted);
      } catch (err) {
        showError(err.message);
      }
    });
  });

  document.getElementById("forecast-form")?.addEventListener("submit", runCustomForecast);
  document.getElementById("refresh-all-btn")?.addEventListener("click", initDashboard);
}

async function initDashboard() {
  clearError();
  try {
    await loadHealth();
    await Promise.all([
      loadDashboardSummary(),
      loadAnalyticsSection(),
      loadForecastAndMetrics(),
    ]);
  } catch (err) {
    showError(`Unable to load live Flask API data: ${err.message}`);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  updateNavOnScroll();
  window.addEventListener("scroll", updateNavOnScroll, { passive: true });
  initNavigation();
  bindControls();
  initDashboard();
});
