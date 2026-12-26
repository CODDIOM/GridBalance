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
  const res = await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp`);
  const data = await res.json();
  const ocppTitle = document.getElementById("ocpp-modal-title");
  const ocppBody = document.getElementById("ocpp-modal-body");
  const ocppModal = document.getElementById("ocpp-modal");
  if (ocppTitle) ocppTitle.textContent = `${String(evseId).toUpperCase()} · OCPP 1.6 SetChargingProfile`;
  if (ocppBody) ocppBody.textContent = JSON.stringify(data, null, 2);
  if (ocppModal && typeof ocppModal.showModal === "function") ocppModal.showModal();
}

async function resetEVSE(evseId) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type: "Soft" }),
  });
}

async function togglePriority(evseId, priority) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/action`, {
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
    if (snap && typeof snap === "object") updateDashboard(snap, true);
  } catch (_) {}
}

async function evseAction(evseId, action) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/action`, {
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
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_phase", phases, assigned_phase }),
  });
}

async function setUrgent(evseId, departure_minutes) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_schedule", target_soc_pct: 90.0, departure_minutes }),
  });
}

async function toggleV2G(evseId, v2g_enabled) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "set_v2g", v2g_enabled, v2g_discharge_a: v2g_enabled ? 10.0 : 0.0 }),
  });
}

async function remoteStartStop(evseId, isConnected) {
  const endpoint = isConnected ? `/api/evse/${encodeURIComponent(evseId)}/remote-stop` : `/api/evse/${encodeURIComponent(evseId)}/remote-start`;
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
        .map((s) => `<option value="${String(s.site_id).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]))}"${s.active ? " selected" : ""}>${String(s.site_id).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]))} · ${Number(s.feeder_limit_a || 0)}A</option>`)
        .join("");
    }
  } catch (_) {}
}

async function switchActiveSite(siteId) {
  const res = await fetch(`/api/sites/${encodeURIComponent(siteId)}/activate`, { method: "POST" });
  if (res.ok) {
    const data = await res.json().catch(() => ({}));
    await refreshSiteInfo();
    if (typeof showActionToast === "function") {
      const siteTr = typeof t === "function" && t("lang_code") === "tr";
      showActionToast(`${siteTr ? "Trafo merkezi" : "Substation"} · ${siteId} (${data.feeder_limit_a || ""} A)`);
    }
    if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
  }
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
    if (typeof showActionToast === "function") {
      const loginTr = typeof t === "function" && t("lang_code") === "tr";
      showActionToast(`${loginTr ? "Giriş yapıldı" : "Signed in"}: ${data.username} (${data.role})`);
    }
  } else if (typeof showActionToast === "function") {
    showActionToast(typeof t === "function" && t("lang_code") === "tr" ? "Kimlik doğrulama başarısız (401)" : "Authentication failed (401)");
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
  const panelScen = document.getElementById("tab-panel-scenarios");
  const panelDer = document.getElementById("tab-panel-der");
  const btnScen = document.getElementById("tab-btn-scenarios");
  const btnDer = document.getElementById("tab-btn-der");
  if (panelScen) panelScen.classList.toggle("hidden", !isScenarios);
  if (panelDer) panelDer.classList.toggle("hidden", isScenarios);
  if (btnScen) btnScen.classList.toggle("active", isScenarios);
  if (btnDer) btnDer.classList.toggle("active", !isScenarios);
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

async function toggleEvseCapPin(evseId, capA) {
  const qs = capA == null ? "" : `?cap_a=${encodeURIComponent(capA)}`;
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/cap${qs}`, { method: "POST" });
  if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
}

async function toggleAdminOverride() {
  const active = !(window._lastSnapshot && window._lastSnapshot.admin_override);
  const res = await fetch(`/api/agent/override?active=${active}`, { method: "POST" });
  const data = res.ok ? await res.json().catch(() => ({})) : {};
  const nextState = typeof data.admin_override === "boolean" ? data.admin_override : active;
  if (window._lastSnapshot) {
    window._lastSnapshot.admin_override = nextState;
    if (!nextState) window._lastSnapshot.agent_cap_a = null;
    if (typeof renderAgentPanel === "function") renderAgentPanel(window._lastSnapshot);
  }
  window._agentSig = null;
  const isTr = typeof t === "function" && t("lang_code") === "tr";
  if (typeof showActionToast === "function") {
    showActionToast(
      nextState
        ? (isTr ? "🔒 Yönetici Kilidi AÇIK — Son söz artık yöneticide!" : "🔒 Admin Override ON — Final say locked to operator!")
        : (isTr ? "🔓 Yönetici Kilidi KAPALI — Kontrol %100 AI Otopilot'ta" : "🔓 Admin Override OFF — 100% control returned to AI")
    );
  }
  if (typeof refreshAgentLog === "function") refreshAgentLog();
  if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
  return nextState;
}

async function resetDemo() {
  if (typeof window.toggleFleetFlow === "function") window.toggleFleetFlow(false);
  document.getElementById("digital-twin-modal")?.close();
  await fetch("/api/reset-demo", { method: "POST" });
  const chatBox = document.getElementById("agent-copilot-answer");
  if (chatBox) { chatBox.innerHTML = ""; delete chatBox.dataset.turns; }
  const fabMsgs = document.getElementById("ai-fab-messages");
  if (fabMsgs) fabMsgs.innerHTML = "";
  try { localStorage.removeItem("gridbalance-agent-chat"); } catch (_) {}
  if (typeof window._syncFabChat === "function") window._syncFabChat();
  window._agentSig = null;
  if (typeof refreshAgentLog === "function") refreshAgentLog();
  if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
  const isTr = typeof t === "function" && t("lang_code") === "tr";
  if (typeof showActionToast === "function") showActionToast(isTr ? "Sahne sıfırlandı — sunuma hazır" : "Demo reset — clean stage ready");
}

async function toggleAutopilot() {
  const enable = !Boolean(window._autopilotEnabled);
  await Promise.all([
    fetch("/api/mode", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: enable ? "soc_priority" : "equal" }) }),
    fetch(`/api/bess/auto?enabled=${enable}`, { method: "POST" }),
    fetch(`/api/derating/auto?enabled=${enable}`, { method: "POST" }),
    fetch("/api/agent/autonomy", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: enable ? "auto" : "shadow" }) }),
    ...(enable ? [fetch("/api/phases/auto-balance", { method: "POST" })] : []),
  ]);
  window._agentSig = null;
  if (typeof refreshAgentLog === "function") refreshAgentLog();
  if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
}

window.EV_VEHICLE_CATALOG = {
  "Togg T10X": { battery_kwh: 88.5, phases: 3, default_soc_pct: 24 },
  "Tesla Model 3": { battery_kwh: 60.0, phases: 3, default_soc_pct: 36 },
  "Tesla Model Y LR": { battery_kwh: 75.0, phases: 3, default_soc_pct: 32 },
  "Renault Zoe": { battery_kwh: 52.0, phases: 3, default_soc_pct: 48 },
  "Renault Megane E-Tech": { battery_kwh: 60.0, phases: 3, default_soc_pct: 34 },
  "BYD Atto 3": { battery_kwh: 60.4, phases: 1, default_soc_pct: 19 },
  "Hyundai Ioniq 5": { battery_kwh: 77.4, phases: 3, default_soc_pct: 28 },
  "Hyundai Ioniq 6": { battery_kwh: 77.4, phases: 3, default_soc_pct: 30 },
  "Kia EV6": { battery_kwh: 77.4, phases: 3, default_soc_pct: 26 },
  "Volvo EX30": { battery_kwh: 69.0, phases: 3, default_soc_pct: 35 },
  "VW ID.4 Pro": { battery_kwh: 77.0, phases: 3, default_soc_pct: 33 },
  "BMW iX1": { battery_kwh: 64.7, phases: 3, default_soc_pct: 40 },
  "MG4 Electric": { battery_kwh: 64.0, phases: 3, default_soc_pct: 29 },
};

function openCustomEvModal(evseId) {
  window._customEvTarget = evseId;
  const dlg = document.getElementById("custom-ev-modal");
  if (!dlg) return;
  const customName = document.getElementById("custom-ev-name");
  const customKwh = document.getElementById("custom-ev-kwh");
  const customSoc = document.getElementById("custom-ev-soc");
  if (customName) customName.value = (window._evModels || {})[evseId] || "Porsche Taycan";
  if (customKwh) customKwh.value = String(((window._customEvCaps || {})[evseId]) || 93.4);
  if (customSoc) customSoc.value = "25";
  dlg.showModal();
}

async function submitCustomEv(ev) {
  ev.preventDefault();
  const evseId = window._customEvTarget || "evse-1";
  const model = (document.getElementById("custom-ev-name")?.value || "Custom EV").trim() || "Custom EV";
  const capKwh = Math.max(10, Math.min(250, Number(document.getElementById("custom-ev-kwh")?.value || 60)));
  const socPct = Math.max(5, Math.min(95, Number(document.getElementById("custom-ev-soc")?.value || 25)));
  window._evModels = window._evModels || {};
  window._customEvCaps = window._customEvCaps || {};
  window._evModels[evseId] = model;
  window._customEvCaps[evseId] = capKwh;
  document.getElementById("custom-ev-modal")?.close();
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/remote-start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idTag: "RFID-CUSTOM-01", connectorId: 1, vehicle_model: model, initial_soc: socPct }),
  });
  if (typeof showActionToast === "function") showActionToast(`${String(evseId).toUpperCase()} · ${model} (${Number(capKwh).toFixed(1)} kWh)`);
  if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
}

async function runFaultRecoveryDemo() {
  if (typeof setAgentMode === "function") await setAgentMode("auto");
  await fetch("/api/evse/evse-2/fault?active=true", { method: "POST" });
  const isTr = typeof t === "function" && t("lang_code") === "tr";
  if (typeof showActionToast === "function") {
    showActionToast(isTr ? "EVSE-2 Arıza enjekte edildi — AI Otopilot < 2 sn içinde onaracak" : "Fault injected on EVSE-2 — AI Autopilot auto-healing (< 2s)");
  }
  await refreshSnapshotNow();
}

async function plugPresetEV(evseId, model) {
  if (model === "__custom__") {
    openCustomEvModal(evseId);
    if (window._lastSnapshot && typeof updateDashboard === "function") updateDashboard(window._lastSnapshot, true);
    return;
  }
  const spec = (window.EV_VEHICLE_CATALOG || {})[model];
  const initialSoc = spec ? spec.default_soc_pct : 30;
  window._evModels = window._evModels || {};
  window._evModels[evseId] = model;
  if (window._customEvCaps) delete window._customEvCaps[evseId];
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/remote-start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idTag: "RFID-FLEET-01", connectorId: 1, vehicle_model: model, initial_soc: initialSoc }),
  });
  if (typeof showActionToast === "function") showActionToast(`${String(evseId).toUpperCase()} · ${model} (${Number(spec?.battery_kwh || 60).toFixed(1)} kWh)`);
  if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
}
