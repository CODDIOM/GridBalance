/**
 * Operator UI controls, EVSE action dispatchers, navigation, OCPP 1.6J / 2.0.1, and live site sync.
 */
(function () {
  if (typeof window === "undefined" || window.IS_STATIC_PAGES) return;
  const origFetch = window.fetch.bind(window);
  window.fetch = async function (url, opts = {}) {
    const reqOpts = { ...opts };
    const savedKey = localStorage.getItem("gridbalance-api-key");
    const savedToken = localStorage.getItem("gridbalance-token");
    const savedOp = localStorage.getItem("gridbalance-operator") || "web-operator";
    if (typeof url === "string" && url.startsWith("/api/")) {
      reqOpts.headers = {
        ...(reqOpts.headers || {}),
        "X-Operator": savedOp,
        ...(savedToken ? { Authorization: `Bearer ${savedToken}` } : {}),
        ...(savedKey ? { "X-API-Key": savedKey } : {}),
      };
    }
    let res = await origFetch(url, reqOpts);
    if (res.status === 401 && typeof url === "string" && url.startsWith("/api/")) {
      const entered = window.prompt("Operator API Key (GRIDBALANCE_API_KEY):");
      if (entered) {
        localStorage.setItem("gridbalance-api-key", entered.trim());
        reqOpts.headers = { ...(reqOpts.headers || {}), "X-API-Key": entered.trim() };
        res = await origFetch(url, reqOpts);
      }
    }
    return res;
  };
})();

async function inspectOCPP(evseId) {
  const res = await fetch(`/api/evse/${evseId}/ocpp`);
  const data = await res.json();
  document.getElementById("ocpp-modal-title").textContent = `${evseId.toUpperCase()} · OCPP 1.6 SetChargingProfile`;
  document.getElementById("ocpp-modal-body").textContent = JSON.stringify(data, null, 2);
  document.getElementById("ocpp-modal").showModal();
}

async function resetEVSE(evseId) {
  await fetch(`/api/evse/${evseId}/reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type: "Soft" }),
  });
}

async function togglePriority(evseId, priority) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_priority", priority }),
  });
}

async function setGridVoltage(voltage) {
  await fetch("/api/grid/voltage", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ voltage_v: Number(voltage) }),
  });
}

async function setMode(mode) {
  await fetch("/api/mode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode }),
  });
}

async function triggerScenario(scenario) {
  await fetch("/api/scenario", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario }),
  });
}

async function toggleTopoEvse(evseId, connected, status) {
  const action = status === "offline" ? "reconnect" : connected ? "unplug" : "plug";
  await evseAction(evseId, action);
}

async function refreshSnapshotNow() {
  if (window.IS_STATIC_PAGES || typeof updateDashboard !== "function") return;
  try {
    const snap = await fetch("/api/snapshot").then((r) => r.json());
    updateDashboard(snap, true);
  } catch (_) {}
}

async function evseAction(evseId, action) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });
  await refreshSnapshotNow();
}

async function togglePhase(evseId, currentPhases, currentAssigned) {
  let phases = 1;
  let assigned_phase = "L1";
  if (currentPhases === 3) {
    phases = 1;
    assigned_phase = "L1";
  } else if (currentAssigned === "L1") {
    phases = 1;
    assigned_phase = "L2";
  } else if (currentAssigned === "L2") {
    phases = 1;
    assigned_phase = "L3";
  } else {
    phases = 3;
    assigned_phase = "L1";
  }
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_phase", phases, assigned_phase }),
  });
}

async function setUrgent(evseId, departure_minutes) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_schedule", target_soc_pct: 90.0, departure_minutes }),
  });
}

async function toggleV2G(evseId, v2g_enabled) {
  await fetch(`/api/evse/${evseId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_v2g", v2g_enabled, v2g_discharge_a: v2g_enabled ? 10.0 : 0.0 }),
  });
}

async function remoteStartStop(evseId, isConnected) {
  const endpoint = isConnected ? `/api/evse/${evseId}/remote-stop` : `/api/evse/${evseId}/remote-start`;
  await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: isConnected ? undefined : JSON.stringify({ idTag: "RFID-UI-01", connectorId: 1 }),
  });
}

async function applySpotTariff() {
  const val = Number(document.getElementById("spot-price-input")?.value || 6.5);
  await fetch("/api/tariff/spot", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spot_price_tl: val }),
  });
}

async function resetSpotTariff() {
  await fetch("/api/tariff/spot", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spot_price_tl: null }),
  });
}

async function refreshSiteInfo() {
  try {
    const res = await fetch("/api/sites");
    const sites = await res.json();
    const sel = document.getElementById("site-selector");
    if (sel && Array.isArray(sites) && sites.length > 0) {
      sel.innerHTML = sites
        .map((s) => `<option value="${s.site_id}"${s.active ? " selected" : ""}>${s.site_id} · ${s.feeder_limit_a}A</option>`)
        .join("");
    }
  } catch (_) {}
}

async function switchActiveSite(siteId) {
  const res = await fetch(`/api/sites/${encodeURIComponent(siteId)}/activate`, { method: "POST" });
  if (res.ok) await refreshSiteInfo();
}

function openOperatorLogin() {
  const modal = document.getElementById("auth-modal");
  const userEl = document.getElementById("auth-username");
  if (userEl) userEl.value = localStorage.getItem("gridbalance-operator") || "admin";
  if (modal && typeof modal.showModal === "function") modal.showModal();
}

async function submitOperatorLogin(event) {
  event.preventDefault();
  const username = (document.getElementById("auth-username")?.value || "admin").trim();
  const apiKey = (document.getElementById("auth-apikey")?.value || "").trim();
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, api_key: apiKey }),
  });
  if (res.ok) {
    const data = await res.json();
    localStorage.setItem("gridbalance-token", data.access_token);
    localStorage.setItem("gridbalance-operator", data.username);
    localStorage.setItem("gridbalance-role", data.role);
    if (apiKey) localStorage.setItem("gridbalance-api-key", apiKey);
    const btn = document.getElementById("btn-operator-auth");
    if (btn) btn.textContent = `🔒 ${data.role}`;
    document.getElementById("auth-modal")?.close();
    if (typeof showActionToast === "function") showActionToast(`Signed in: ${data.username} (${data.role})`);
  } else if (typeof showActionToast === "function") {
    showActionToast("Authentication failed (401)");
  }
}

function logoutOperator() {
  ["gridbalance-token", "gridbalance-operator", "gridbalance-role", "gridbalance-api-key"].forEach((k) => localStorage.removeItem(k));
  const btn = document.getElementById("btn-operator-auth");
  if (btn) btn.textContent = "🔒";
  document.getElementById("auth-modal")?.close();
}

function setAlertFilter(severity, btn) {
  window._alertFilter = severity;
  document.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("active"));
  if (btn) btn.classList.add("active");
  if (window._lastSnapshot) updateDashboard(window._lastSnapshot, true);
}

function switchControlTab(tab) {
  const isScenarios = tab === "scenarios";
  document.getElementById("tab-panel-scenarios").classList.toggle("hidden", !isScenarios);
  document.getElementById("tab-panel-der").classList.toggle("hidden", isScenarios);
  document.getElementById("tab-btn-scenarios").classList.toggle("active", isScenarios);
  document.getElementById("tab-btn-der").classList.toggle("active", !isScenarios);
}

function switchPage(page, btn) {
  document.querySelectorAll(".view-section").forEach((el) => el.classList.add("hidden"));
  const target = document.getElementById(`view-${page}`);
  if (target) target.classList.remove("hidden");
  document.querySelectorAll(".nav-tab").forEach((el) => el.classList.remove("active"));
  if (btn) btn.classList.add("active");
  window.scrollTo({ top: 0, behavior: "instant" });
  if (page === "overview" && typeof feederChart !== "undefined") {
    feederChart.resize();
  }
  if (page === "chargers" && typeof evseBarChart !== "undefined" && evseBarChart) {
    evseBarChart.resize();
    if (typeof chargersMixChart !== "undefined" && chargersMixChart) chargersMixChart.resize();
  }
  if (page === "audit") {
    if (typeof auditCostChart !== "undefined" && auditCostChart) auditCostChart.resize();
    if (typeof auditEvseShareChart !== "undefined" && auditEvseShareChart) auditEvseShareChart.resize();
  }
}

async function clearAlerts() {
  await fetch("/api/alerts", { method: "DELETE" });
}

async function setSimSpeed(val) {
  const paused = val === "paused";
  const speed_multiplier = paused ? 1.0 : Number(val);
  await fetch("/api/sim/speed", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ speed_multiplier, paused }),
  });
}

async function setBaseLoad(val) {
  await fetch("/api/sim/base-load", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ base_load_a: Number(val) }),
  });
  await refreshSnapshotNow();
}

async function resetDemo() {
  await fetch("/api/reset-demo", { method: "POST" });
}

async function toggleAutopilot() {
  const enable = !Boolean(window._autopilotEnabled);
  await Promise.all([
    fetch("/api/mode", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: enable ? "soc_priority" : "equal" }) }),
    fetch(`/api/bess/auto?enabled=${enable}`, { method: "POST" }),
    fetch(`/api/derating/auto?enabled=${enable}`, { method: "POST" }),
    ...(enable ? [fetch("/api/phases/auto-balance", { method: "POST" })] : []),
  ]);
}
