// Dataset CSV uploader (with automatic Kaggle kW/W/MW -> 400V 3-phase A converter) and Audit table.
const auditIsTr = () => typeof t === "function" && t("lang_code") === "tr";
const auditEsc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const auditArg = (v) => auditEsc(String(v == null ? "" : v).replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/\r/g, "\\r").replace(/\n/g, "\\n"));
function parseSmartMeterCSV(text) {
  const lines = text.trim().split(/\r?\n/).filter(Boolean);
  if (lines.length < 2) return [];

  const delim = lines[0].includes(";") && !lines[0].includes(",") ? ";" : ",";
  const headers = lines[0].split(delim).map((h) => h.trim().toLowerCase().replace(/["']/g, ""));

  const findCol = (candidates) => headers.findIndex((h) => candidates.some((c) => h === c || h.includes(c)));
  const ampIdx = findCol(["base_load_a", "base", "current_a", "global_intensity"]);
  const kwIdx = findCol(["global_active_power", "power_kw", "load_kw", "kw", "power", "mw", "watt"]);
  const solarAmpIdx = findCol(["solar_a", "solar"]);
  const solarPowerIdx = findCol(["ac_power", "pv_kw", "solar_kw"]);
  const evIdx = findCol(["evs_connected", "active_evs", "evs"]);

  const toAmps = (val, headerName) => {
    const n = Number(val);
    if (Number.isNaN(n)) return null;
    if (headerName.includes("mw")) return (n * 1_000_000) / (Math.sqrt(3) * 400);
    if (headerName.includes("watt") || headerName === "w") return n / (Math.sqrt(3) * 400);
    // Default power unit: kW -> 400V 3-phase A
    return (n * 1000) / (Math.sqrt(3) * 400);
  };

  const rawRows = lines
    .slice(1, 241) // Cap at 240 rows for smooth 2s replay
    .map((line) => {
      const cols = line.split(delim).map((c) => c.trim().replace(/["']/g, ""));
      let baseA = null;
      if (ampIdx >= 0) baseA = Number(cols[ampIdx]);
      else if (kwIdx >= 0) baseA = toAmps(cols[kwIdx], headers[kwIdx]);
      else baseA = Number(cols[0]);

      if (baseA === null || Number.isNaN(baseA)) return null;

      let solarA = 0;
      if (solarAmpIdx >= 0 && !headers[solarAmpIdx].includes("kw")) {
        solarA = Number(cols[solarAmpIdx]) || 0;
      } else if (solarPowerIdx >= 0) {
        solarA = toAmps(cols[solarPowerIdx], headers[solarPowerIdx]) || 0;
      }

      const evs = evIdx >= 0 ? Math.max(0, Math.min(4, Math.round(Number(cols[evIdx]) || 3))) : 3;
      return { base_load_a: baseA, solar_a: Math.max(0, solarA), evs_connected: evs };
    })
    .filter(Boolean);

  if (!rawRows.length) return [];

  // Normalize large regional/MW datasets into 15-82 A building feeder scale
  const maxBase = Math.max(...rawRows.map((r) => r.base_load_a));
  const minBase = Math.min(...rawRows.map((r) => r.base_load_a));
  if (maxBase > 90) {
    const span = Math.max(1e-3, maxBase - minBase);
    rawRows.forEach((r) => {
      r.base_load_a = Number((15 + ((r.base_load_a - minBase) / span) * 67).toFixed(1));
    });
  } else {
    rawRows.forEach((r) => {
      r.base_load_a = Number(Math.max(5, Math.min(90, r.base_load_a)).toFixed(1));
    });
  }

  const maxSolar = Math.max(...rawRows.map((r) => r.solar_a));
  if (maxSolar > 30) {
    rawRows.forEach((r) => {
      r.solar_a = Number(((r.solar_a / maxSolar) * 28).toFixed(1));
    });
  } else {
    rawRows.forEach((r) => {
      r.solar_a = Number(r.solar_a.toFixed(1));
    });
  }

  return rawRows;
}

async function uploadDatasetCSV(input) {
  const file = input.files?.[0];
  if (!file) return;
  const text = await file.text();
  const samples = parseSmartMeterCSV(text);
  if (samples.length > 0) {
    const minA = Math.min(...samples.map((s) => Number(s.base_load_a))).toFixed(1);
    const maxA = Math.max(...samples.map((s) => Number(s.base_load_a))).toFixed(1);
    const dsBadge = document.getElementById("dataset-status");
    if (dsBadge) {
      dsBadge.classList.remove("hidden");
      dsBadge.textContent = `${auditIsTr() ? "Yüklendi" : "Loaded"}: ${file.name} · ${samples.length} ${auditIsTr() ? "satır" : "rows"} (${minA}–${maxA} A)`;
    }
    await fetch("/api/dataset/replay", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ samples }),
    });
  }
  input.value = "";
}

function downloadSampleCSV() {
  const content = [
    "timestamp;Global_active_power;AC_POWER;evs_connected",
    "2026-05-01 00:00;13.5;0.0;2",
    "2026-05-01 04:00;12.8;0.0;2",
    "2026-05-01 08:00;29.9;8.4;3",
    "2026-05-01 12:00;40.4;19.0;4",
    "2026-05-01 16:00;44.0;7.9;3",
    "2026-05-01 18:00;45.2;0.5;3",
    "2026-05-01 21:00;28.5;0.0;2",
  ].join("\n");
  const blob = new Blob([content], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "sample_kaggle_smart_meter.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function refreshSessions() {
  try {
    const evseFilter = document.getElementById("session-evse-filter")?.value || "";
    const statusFilter = document.getElementById("session-status-filter")?.value || "";
    const params = new URLSearchParams({ limit: "8" });
    if (evseFilter) params.set("evse_id", evseFilter);
    if (statusFilter) params.set("status", statusFilter);
    const [res, billRes] = await Promise.all([
      fetch(`/api/sessions?${params.toString()}`),
      fetch("/api/billing"),
    ]);
    if (billRes.ok) {
      const b = await billRes.json();
      const be = document.getElementById("bill-energy");
      const bc = document.getElementById("bill-cost");
      const bs = document.getElementById("bill-saved");
      const bco2 = document.getElementById("bill-co2");
      const bmp = document.getElementById("bill-monthly-proj");
      if (be) be.textContent = `${Number(b.total_energy_kwh || 0).toFixed(3)} kWh`;
      if (bc) bc.textContent = `${Number(b.total_session_cost_tl || 0).toFixed(2)} TL`;
      if (bs) bs.textContent = `${Number(b.estimated_cost_saved_tl || 0).toFixed(2)} TL`;
      if (bco2) { const kg = Number(b.total_energy_kwh || 0) * 0.42; bco2.textContent = `${kg.toFixed(2)} kg (${(kg / 21).toFixed(2)} ${auditIsTr() ? "ağaç" : "trees"})`; }
      if (bmp) bmp.textContent = `${Number(b.projected_monthly_savings_tl ?? (b.estimated_cost_saved_tl || 0) * 30).toFixed(2)} TL`;
      const strip = document.getElementById("per-evse-billing-strip");
      if (strip && b.per_evse) {
        const curSel = document.getElementById("session-evse-filter")?.value || "";
        strip.innerHTML = Object.entries(b.per_evse)
          .map(([id, v]) => `<button type="button" class="phase-pill billing-pill-btn${curSel === id ? " active" : ""}" data-id="${auditArg(id)}" onclick="toggleSessionEvseFilter(this.dataset.id)">${auditEsc(String(id).toUpperCase())} <strong>${Number(v.energy_kwh || 0).toFixed(2)} kWh · ${Number(v.cost_tl || 0).toFixed(2)} TL</strong></button>`)
          .join("");
      }
    }
    const rawRows = await res.json();
    const safeRows = Array.isArray(rawRows) ? rawRows : [];
    const q = (document.getElementById("session-search")?.value || "").trim().toLowerCase();
    const rows = q ? safeRows.filter((s) => `${s?.session_id || ""} ${s?.evse_id || ""} ${s?.status || ""}`.toLowerCase().includes(q)) : safeRows;
    const tbody = document.getElementById("sessions-tbody");
    if (!tbody) return;
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="color:var(--muted);">${typeof t === "function" ? t("no_sessions") : "No matching sessions."}</td></tr>`;
    } else {
      tbody.innerHTML = rows
        .map(
          (s) => `
        <tr>
          <td><code>${auditEsc(s.session_id)}</code></td>
          <td>${auditEsc(String(s.evse_id || "").toUpperCase())}</td>
          <td>${Number(s.energy_kwh || 0).toFixed(3)}</td>
          <td>${Number(s.cost_tl || 0).toFixed(2)} TL</td>
          <td>${Number(s.peak_current_a || 0).toFixed(1)} A</td>
          <td>${auditEsc(s.throttle_events ?? "")}</td>
          <td><span class="evse-status ${s.status === "active" ? "status-charging" : "status-idle"}">${auditEsc(typeof t === "function" ? t(`status_${s.status}`) : s.status)}</span></td>
        </tr>`
        )
        .join("");
    }

    const ocppRes = await fetch("/api/ocpp/logs");
    const ocppList = document.getElementById("ocpp-live-list");
    if (ocppRes.ok && ocppList) {
      const logs = await ocppRes.json();
      window._ocppLogsCache = logs;
      const actionFilter = document.getElementById("ocpp-action-filter")?.value || "";
      const indexed = logs.map((l, idx) => ({ l, idx })).filter(({ l }) => {
        if (!actionFilter) return true;
        if (actionFilter === "2.0.1") return JSON.stringify(l.payload || {}).includes("2.0.1") || String(l.action || "").includes("Event") || String(l.action || "").includes("Variables") || String(l.action || "").includes("Report");
        return String(l.action || "").includes(actionFilter);
      });
      if (indexed.length) {
        ocppList.innerHTML = indexed
          .map(({ l, idx }) => {
            const rawPtxt = JSON.stringify(l.payload);
            const pTxt = auditEsc(rawPtxt);
            const cls = /Fault|Inoperative|Reject/i.test(`${l.action} ${rawPtxt}`) ? " ocpp-item-crit" : /Reset|Security|Unlock/i.test(`${l.action} ${rawPtxt}`) ? " ocpp-item-warn" : "";
            const healed = l.payload && l.payload.healed_by === "ai-agent" ? `<span class="ai-healed-pill">✨ AI</span>` : "";
            return `<li class="alert-item info ocpp-clickable${cls}" data-idx="${idx}" tabindex="0" role="button" onclick="inspectOcppLog(Number(this.dataset.idx))" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();inspectOcppLog(Number(this.dataset.idx));}"><span class="alert-meta">${new Date(l.timestamp).toLocaleTimeString()} · ${auditEsc(String(l.evse_id || "").toUpperCase())} ${healed}</span><strong>[Call] ${auditEsc(l.action)}</strong> <code>${pTxt}</code></li>`;
          })
          .join("");
      } else if (logs.length) {
        const noMatch = typeof t === "function" && t("lang_code") === "tr" ? `Filtreye uyan çerçeve yok (${actionFilter}).` : `No frames match filter (${actionFilter}).`;
        ocppList.innerHTML = `<li class="alert-item info">${auditEsc(noMatch)}</li>`;
      } else {
        const waitMsg = typeof t === "function" && t("lang_code") === "tr" ? "OCPP 1.6J çerçeveleri bekleniyor..." : "Waiting for OCPP 1.6J frames...";
        ocppList.innerHTML = `<li class="alert-item info">${waitMsg}</li>`;
      }
    }
    const pm = document.getElementById("print-report-meta");
    if (pm) pm.textContent = `GridBalance-IoT ${window.GRIDBALANCE_VERSION || "v3.100.0"} · ${Math.round(window._lastFeederLimitA || 100)} A ${auditIsTr() ? "3 Fazlı EVSE Denetim Raporu" : "3-Phase EVSE Audit Report"} · ${new Date().toLocaleString()}`;
  } catch (_) {}
}

function inspectTopoNode(node) {
  const s = window._lastSnapshot;
  const modal = document.getElementById("ocpp-modal");
  const title = document.getElementById("ocpp-modal-title");
  const body = document.getElementById("ocpp-modal-body");
  if (!s || !modal || !title || !body) return;
  const isTr = typeof t === "function" && t("lang_code") === "tr";
  if (node === "meter") {
    title.textContent = isTr ? "400 V 3-Faz Besleyici Sayaç · Modbus FC 0x04" : "400 V 3-Phase Feeder Meter · Modbus FC 0x04";
    body.textContent = JSON.stringify({
      feeder_limit_a: s.feeder_limit_a, effective_feeder_limit_a: s.effective_feeder_limit_a,
      voltage_v: s.voltage_v, frequency_hz: s.frequency_hz, power_factor: s.power_factor,
      phase_loads_a: s.phase_loads_a, transformer_temp_c: s.transformer_temp_c,
      der: { solar_a: s.solar_generation_a, bess_a: s.bess_discharge_a, v2g_a: s.v2g_total_a },
      base_load_a: s.base_load_a, net_base_load_a: s.net_base_load_a, headroom_a: s.headroom_a,
    }, null, 2);
  } else {
    title.textContent = isTr ? "Control Core · 2 sn Kapalı Döngü & IEC 61851-1 PWM" : "Control Core · 2s Closed-Loop & IEC 61851-1 PWM";
    const pwm = Object.fromEntries((s.evses || []).map((e) => [e.evse_id, { current_a: e.current_a, ocpp_cap_a: e.allocated_limit_a, cp_pwm_duty_pct: e.current_a >= 6 ? Math.min(96, Number((e.current_a / 0.6).toFixed(1))) : 0, phase: e.phases === 1 ? e.assigned_phase : "3P" }]));
    body.textContent = JSON.stringify({
      allocation_mode: s.allocation_mode, autopilot: Boolean(window._autopilotEnabled), agent_mode: s.agent_mode || "shadow",
      exceedance_pct: s.kpis?.exceedance_pct, throttle_latency_ms: s.kpis?.last_throttle_latency_ms,
      lwt_recovery_s: s.kpis?.last_offline_recovery_s, mqtt_v5_tls: true, evse_pwm_duty_1khz: pwm,
    }, null, 2);
  }
  modal.showModal();
}

function toggleSessionEvseFilter(evseId) {
  const sel = document.getElementById("session-evse-filter");
  if (!sel) return;
  sel.value = sel.value === evseId ? "" : evseId;
  refreshSessions();
}

let _toastTimer = null;
function showActionToast(msg) {
  const el = document.getElementById("action-toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => el.classList.add("hidden"), 2400);
}

function getOcppTargetEvse() {
  return document.getElementById("ocpp-evse-select")?.value || "evse-1";
}

function openOcppConsole(evseId) {
  const sel = document.getElementById("ocpp-evse-select");
  if (sel) sel.value = evseId;
  const adv = document.querySelector("#view-audit details.inline-advanced");
  if (adv) adv.open = true;
  const auditTab = document.querySelector("button[data-i18n='nav_audit']");
  if (typeof switchPage === "function") switchPage("audit", auditTab);
  refreshSessions();
}

function inspectOcppLog(idx) {
  const entry = (window._ocppLogsCache || [])[idx];
  const modal = document.getElementById("ocpp-modal");
  const title = document.getElementById("ocpp-modal-title");
  const body = document.getElementById("ocpp-modal-body");
  if (!entry || !modal || !title || !body) return;
  title.textContent = `${String(entry.evse_id || "evse").toUpperCase()} · [Call] ${entry.action}`;
  body.textContent = JSON.stringify(entry, null, 2);
  modal.showModal();
}

async function clearOcppLogs() {
  await fetch("/api/ocpp/logs", { method: "DELETE" });
  const ocppList = document.getElementById("ocpp-live-list");
  const waitMsg = typeof t === "function" && t("lang_code") === "tr" ? "OCPP 1.6J çerçeveleri bekleniyor..." : "Waiting for OCPP 1.6J frames...";
  if (ocppList) ocppList.innerHTML = `<li class="alert-item info">${waitMsg}</li>`;
}

async function triggerOcppMeter(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/trigger-meter`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · TriggerMessage MeterValues`);
  await refreshSessions();
}

async function triggerOcppGetConfig(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/get-config`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · GetConfiguration`);
  await refreshSessions();
}

async function bulkEvseAction(action) {
  await fetch(`/api/evses/bulk?action=${encodeURIComponent(action)}`, { method: "POST" });
  showActionToast(`Fleet · ${String(action).toUpperCase()}`);
}

async function unlockConnector(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/unlock`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · UnlockConnector`);
  await refreshSessions();
}

async function clearOcppCache(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/clear-cache`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · ClearCache`);
  await refreshSessions();
}

async function triggerOcpp2Security(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/security-event`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 SecurityEvent`);
  await refreshSessions();
}

async function triggerOcpp2Tx(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/transaction-event`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 TransactionEvent`);
  await refreshSessions();
}

async function triggerOcpp2Vars(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/get-variables`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 GetVariables`);
  await refreshSessions();
}

async function triggerOcpp2SetVars(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/set-variables`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 SetVariables`);
  await refreshSessions();
}

async function triggerOcpp2Report(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/notify-report`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 NotifyReport`);
  await refreshSessions();
}

async function triggerOcpp2Boot(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/boot-notification`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 BootNotification`);
  await refreshSessions();
}

async function triggerOcpp2Heartbeat(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/heartbeat`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 Heartbeat`);
  await refreshSessions();
}

async function triggerOcpp2Status(evseId = getOcppTargetEvse()) {
  await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201/status-notification`, { method: "POST" });
  showActionToast(`${String(evseId).toUpperCase()} · 2.0.1 StatusNotification`);
  await refreshSessions();
}

async function inspectOcpp2Model(evseId = getOcppTargetEvse()) {
  const res = await fetch(`/api/evse/${encodeURIComponent(evseId)}/ocpp201`);
  const data = await res.json();
  const auditTitle = document.getElementById("ocpp-modal-title");
  const auditBody = document.getElementById("ocpp-modal-body");
  const auditModal = document.getElementById("ocpp-modal");
  if (auditTitle) auditTitle.textContent = `${String(evseId).toUpperCase()} · OCPP 2.0.1 Device Model`;
  if (auditBody) auditBody.textContent = JSON.stringify(data, null, 2);
  if (auditModal && typeof auditModal.showModal === "function") auditModal.showModal();
}

async function copyModalJson() {
  const body = document.getElementById("ocpp-modal-body");
  const btn = document.getElementById("btn-copy-modal-json");
  if (!body) return;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(body.textContent || "");
    }
  } catch (_) {}
  showActionToast(auditIsTr() ? "JSON panoya kopyalandı" : "JSON copied to clipboard");
  if (btn) {
    const prev = btn.textContent;
    btn.textContent = auditIsTr() ? "Kopyalandı ✓" : "Copied ✓";
    setTimeout(() => { btn.textContent = prev || (auditIsTr() ? "JSON Kopyala" : "Copy JSON"); }, 1400);
  }
}

async function loadPresetDataset(name) {
  const res = await fetch(`/api/dataset/preset?name=${encodeURIComponent(name)}`, { method: "POST" });
  const badge = document.getElementById("dataset-status");
  if (badge && res.ok) {
    const info = await res.json();
    badge.textContent = `${auditIsTr() ? "Yüklendi" : "Loaded"}: ${name} · ${info.count || 12} ${auditIsTr() ? "aralık" : "intervals"}`;
    badge.classList.remove("hidden");
  }
}

async function resetSessionFilters() {
  const eSel = document.getElementById("session-evse-filter");
  const sSel = document.getElementById("session-status-filter");
  const qInp = document.getElementById("session-search");
  if (eSel) eSel.value = "";
  if (sSel) sSel.value = "";
  if (qInp) qInp.value = "";
  await refreshSessions();
}

async function scrubDatasetHour(hour) {
  const lbl = document.getElementById("scrubber-hour-label");
  if (lbl) lbl.textContent = `${String(hour).padStart(2, "0")}:00`;
  await fetch(`/api/dataset/hour?hour=${encodeURIComponent(hour)}`, { method: "POST" });
  await updateSolarShareBadge();
}

async function jumpDatasetHour(hour) {
  const slider = document.getElementById("dataset-hour-slider");
  if (slider) slider.value = String(hour);
  await scrubDatasetHour(hour);
}

let scrubberTimer = null;
function toggleScrubberPlay() {
  const btn = document.getElementById("btn-scrubber-play");
  if (scrubberTimer) {
    clearInterval(scrubberTimer);
    scrubberTimer = null;
    if (btn) {
      btn.classList.remove("active");
      btn.innerHTML = auditIsTr() ? "&#9654; 24s Oto" : "&#9654; 24h Auto";
    }
    return;
  }
  if (btn) {
    btn.classList.add("active");
    btn.innerHTML = auditIsTr() ? "&#10074;&#10074; Duraklat" : "&#10074;&#10074; Pause";
  }
  scrubberTimer = setInterval(() => {
    const slider = document.getElementById("dataset-hour-slider");
    const next = ((Number(slider ? slider.value : 12) + 1) % 24);
    jumpDatasetHour(next);
  }, 1500);
}

async function updateSolarShareBadge() {
  try {
    const [res, epdkRes, effRes, auditRes] = await Promise.all([
      fetch("/api/summary"),
      fetch("/api/tariffs/epdk"),
      fetch("/api/analytics/efficiency"),
      fetch("/api/audit/verify"),
    ]);
    const el = document.getElementById("bill-solar-share");
    const fs = document.getElementById("bill-fleet-soc");
    if (res.ok) {
      const s = await res.json();
      if (el) el.textContent = `${Number(s.solar_share_pct || 0).toFixed(1)}%`;
      const readyWord = typeof t === "function" && t("lang_code") === "tr" ? "hazır" : "ready";
      if (fs) fs.textContent = `${Number(s.avg_soc_pct || 0).toFixed(1)}% (${s.ready_evs || 0} ${readyWord})`;
    }
    const epdkPill = document.getElementById("epdk-live-pill");
    if (epdkRes.ok && epdkPill) {
      const t = await epdkRes.json();
      epdkPill.textContent = `${t.active_tier || "standard"} · ${Number(t.active_rate_tl_per_kwh || 3.2).toFixed(2)} TL/kWh`;
    }
    const effPill = document.getElementById("peak-shaving-kw-pill");
    if (effRes.ok && effPill) {
      const eff = await effRes.json();
      effPill.textContent = `${Number(eff.peak_shaving_kw || 0).toFixed(2)} kW (${Number(eff.epdk_peak_savings_pct || 62.2).toFixed(1)}%)`;
    }
    const shaBadge = document.getElementById("audit-integrity-badge");
    if (auditRes.ok && shaBadge) {
      const a = await auditRes.json();
      shaBadge.textContent = a.valid ? (auditIsTr() ? `SHA-256: Geçerli (${a.entries_checked || 0})` : `SHA-256: Valid (${a.entries_checked || 0})`) : (auditIsTr() ? "SHA-256: Kurcalama Uyarısı" : "SHA-256: Tamper Alert");
      shaBadge.className = `status-pill ${a.valid ? "online" : "offline"}`;
    }
  } catch (_) {}
}
async function inspectAuditChain() {
  try {
    const res = await fetch("/api/audit/verify");
    const data = res.ok ? await res.json() : (window._lastAuditVerify || { valid: false });
    const modal = document.getElementById("ocpp-modal");
    const title = document.getElementById("ocpp-modal-title");
    const body = document.getElementById("ocpp-modal-body");
    if (!modal || !title || !body) return;
    title.textContent = "SHA-256 Tamper-Evident Audit Chain Verification";
    body.textContent = JSON.stringify(data, null, 2);
    modal.showModal();
  } catch (_) {}
}

updateSolarShareBadge();
setInterval(updateSolarShareBadge, 4000);
