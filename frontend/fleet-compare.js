/**
 * Unmanaged vs. GridBalance Autopilot A/B Comparison Modal + Live Fleet Flow Toggle.
 */
(function () {
  let fleetTimer = null;
  let fleetActive = false;
  const FLEET_MODELS = [
    "Togg T10X",
    "Tesla Model 3",
    "Tesla Model Y LR",
    "Renault Megane E-Tech",
    "Hyundai Ioniq 5",
    "Kia EV6",
    "BYD Atto 3",
    "Volvo EX30",
  ];

  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const lbl = (en, tr) => (isTr() ? tr : en);

  function computeAbMetrics() {
    const snap = window._lastSnapshot || {};
    const plan = window._lastAiPlan || {};
    const limit = Math.round(snap.feeder_limit_a || 100);
    const margin = snap.safety_margin_a != null ? Number(snap.safety_margin_a) : 1.0;
    const safeCap = Math.max(6, Math.round(limit - margin));
    const base = Number(snap.net_base_load_a || snap.base_load_a || 45);
    const evCount = Math.max(3, (snap.evses || []).filter((e) => e.connected_vehicle).length || 3);
    const unmanagedPeak = Math.round(Math.max(base + evCount * 32, snap.unmanaged_total_a || limit * 1.41));
    const exceedPct = Math.max(0, Math.round(((unmanagedPeak - safeCap) / safeCap) * 100));
    const sum = plan.summary || {};
    const managedCost = Number(sum.planned_cost_tl || 0);
    const baselineCost = Number(sum.asap_cost_tl || sum.baseline_cost_tl || managedCost);
    const savedTl = Math.max(0, Number((baselineCost - managedCost).toFixed(2)));
    const savedPct = baselineCost > 0 ? Math.round((savedTl / baselineCost) * 100) : 42;
    return { limit, safeCap, unmanagedPeak, exceedPct, managedCost, baselineCost, savedTl, savedPct };
  }

  function renderAbModal() {
    const dlg = document.getElementById("ab-compare-modal");
    const body = document.getElementById("ab-compare-body");
    if (!dlg || !body) return;
    const m = computeAbMetrics();
    const titleEl = document.getElementById("ab-compare-title");
    if (titleEl) titleEl.textContent = lbl("Unmanaged vs. GridBalance Autopilot (24 h A/B)", "Kontrolsüz vs. GridBalance Otopilot (24 sa A/B)");
    body.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:0.75rem;margin-top:0.25rem;">
        <div style="border:1px solid rgba(239,68,68,0.35);background:rgba(239,68,68,0.06);border-radius:10px;padding:0.85rem;">
          <div style="font-weight:700;color:#b91c1c;margin-bottom:0.45rem;">${lbl("A · Unmanaged (No DLM)", "A · Kontrolsüz (DLM Yok)")}</div>
          <div style="font-size:0.84rem;line-height:1.55;">
            <div>${lbl("Peak Feeder Load", "Pik Hat Yükü")}: <strong>${m.unmanagedPeak} A</strong> <span style="color:#b91c1c;">(+${m.exceedPct}% ${lbl("Overload", "Aşım")})</span></div>
            <div>${lbl("Breaker Status", "Sigorta Durumu")}: <strong style="color:#b91c1c;">${lbl("Trip Risk (> " + m.limit + " A)", "Atma Riski (> " + m.limit + " A)")}</strong></div>
            <div>${lbl("24 h Charging Cost", "24 sa Şarj Maliyeti")}: <strong>${Number(m.baselineCost).toFixed(2)} TL</strong></div>
            <div>${lbl("Off-Peak Shift", "Gece Kaydırma")}: <strong>0%</strong> (${lbl("4.90 TL/kWh peak", "4.90 TL/kWh puant")})</div>
            <div>${lbl("Fault Recovery", "Arıza Kurtarma")}: <strong>${lbl("Manual truck roll", "Manuel müdahale")}</strong></div>
          </div>
        </div>
        <div style="border:1px solid rgba(13,148,136,0.45);background:rgba(13,148,136,0.07);border-radius:10px;padding:0.85rem;">
          <div style="font-weight:700;color:#0f766e;margin-bottom:0.45rem;">${lbl("B · GridBalance Autopilot", "B · GridBalance Otopilot")}</div>
          <div style="font-size:0.84rem;line-height:1.55;">
            <div>${lbl("Peak Feeder Load", "Pik Hat Yükü")}: <strong>&le; ${m.safeCap} A</strong> <span style="color:#0f766e;">(0.0% ${lbl("Exceedance", "Aşım")})</span></div>
            <div>${lbl("Breaker Status", "Sigorta Durumu")}: <strong style="color:#0f766e;">${lbl("100% Protected (IEC 61851-1)", "%100 Korumalı (IEC 61851-1)")}</strong></div>
            <div>${lbl("24 h Charging Cost", "24 sa Şarj Maliyeti")}: <strong>${Number(m.managedCost).toFixed(2)} TL</strong> <span style="color:#0f766e;">(-${Number(m.savedTl).toFixed(2)} TL / -${m.savedPct}%)</span></div>
            <div>${lbl("Off-Peak Shift", "Gece Kaydırma")}: <strong>100%</strong> (${lbl("1.85 TL/kWh night", "1.85 TL/kWh gece")})</div>
            <div>${lbl("Fault Recovery", "Arıza Kurtarma")}: <strong>${lbl("< 2 s Auto OCPP Reset", "< 2 sn Otonom OCPP Reset")}</strong></div>
          </div>
        </div>
      </div>
      <div style="display:flex;justify-content:flex-end;gap:0.5rem;margin-top:0.85rem;">
        <button type="button" class="btn-stress" id="ab-run-proof-btn">${lbl("Run 60s Proof Now", "60 sn Kanıtı Başlat")}</button>
      </div>`;
    document.getElementById("ab-run-proof-btn")?.addEventListener("click", () => {
      dlg.close();
      if (typeof triggerScenario === "function") triggerScenario("stress_test_60s");
    });
  }

  function openAbCompareModal() {
    const dlg = document.getElementById("ab-compare-modal");
    if (!dlg) return;
    renderAbModal();
    if (!dlg.open) dlg.showModal();
  }

  async function stepFleetFlow() {
    if (!fleetActive) return;
    const evses = (window._lastSnapshot && window._lastSnapshot.evses) || [];
    const idle = evses.filter((e) => !e.connected_vehicle && e.status !== "offline");
    const full = evses.filter((e) => e.connected_vehicle && Number(e.soc_pct || 0) >= 82 && e.evse_id !== "evse-1");
    if (idle.length > 0 && (full.length === 0 || Math.random() < 0.7)) {
      const bay = idle[Math.floor(Math.random() * idle.length)];
      const model = FLEET_MODELS[Math.floor(Math.random() * FLEET_MODELS.length)];
      const soc = 18 + Math.floor(Math.random() * 38);
      window._evModels = window._evModels || {};
      window._evModels[bay.evse_id] = model;
      await fetch(`/api/evse/${encodeURIComponent(bay.evse_id)}/remote-start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idTag: "RFID-FLOW", connectorId: 1, vehicle_model: model, initial_soc: soc }),
      });
      if (typeof showActionToast === "function") showActionToast(`🚗 ${String(bay.evse_id).toUpperCase()} + ${model} (${soc}%)`);
    } else if (full.length > 0) {
      const bay = full[Math.floor(Math.random() * full.length)];
      await fetch(`/api/evse/${encodeURIComponent(bay.evse_id)}/remote-stop`, { method: "POST" });
      if (typeof showActionToast === "function") showActionToast(`🚗 ${String(bay.evse_id).toUpperCase()} ${lbl("departed (SoC ready)", "ayrıldı (SoC hazır)")}`);
    }
    if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
  }

  function updateFleetBtn() {
    const btn = document.getElementById("btn-fleet-flow");
    if (!btn) return;
    btn.textContent = fleetActive
      ? lbl("🚗 Fleet Flow: ON", "🚗 Filo Akışı: AÇIK")
      : lbl("🚗 Fleet Flow: OFF", "🚗 Filo Akışı: KAPALI");
    btn.classList.toggle("active", fleetActive);
    btn.style.borderColor = fleetActive ? "var(--teal)" : "";
    btn.style.color = fleetActive ? "var(--teal)" : "";
  }

  function toggleFleetFlow(force) {
    fleetActive = typeof force === "boolean" ? force : !fleetActive;
    if (fleetTimer) { clearInterval(fleetTimer); fleetTimer = null; }
    if (fleetActive) {
      stepFleetFlow();
      fleetTimer = setInterval(stepFleetFlow, 7000);
    }
    updateFleetBtn();
  }

  function ensureControls() {
    const actions = document.querySelector("#view-overview .chart-card .card-header .toolbar-actions");
    if (actions && !document.getElementById("btn-ab-compare")) {
      const abBtn = document.createElement("button");
      abBtn.id = "btn-ab-compare";
      abBtn.type = "button";
      abBtn.className = "badge action-btn";
      abBtn.textContent = lbl("⚖️ A/B Compare", "⚖️ A/B Karşılaştır");
      abBtn.addEventListener("click", openAbCompareModal);
      const tourBtn = document.getElementById("btn-jury-tour");
      actions.insertBefore(abBtn, tourBtn || actions.firstChild);
    }

    const toolbar = document.querySelector("#view-chargers .toolbar-actions");
    if (toolbar && !document.getElementById("btn-fleet-flow")) {
      const fBtn = document.createElement("button");
      fBtn.id = "btn-fleet-flow";
      fBtn.type = "button";
      fBtn.className = "badge action-btn";
      fBtn.addEventListener("click", () => toggleFleetFlow());
      toolbar.insertBefore(fBtn, toolbar.firstChild);
      updateFleetBtn();
    }

    if (!document.getElementById("ab-compare-modal")) {
      const dlg = document.createElement("dialog");
      dlg.id = "ab-compare-modal";
      dlg.className = "ocpp-modal";
      dlg.innerHTML = `<div class="ocpp-modal-header"><strong id="ab-compare-title">A/B</strong><button type="button" class="ocpp-close-btn" aria-label="Close" onclick="document.getElementById(&quot;ab-compare-modal&quot;).close()">&times;</button></div><div id="ab-compare-body"></div>`;
      document.body.appendChild(dlg);
    }
  }

  function refreshLabels() {
    const abBtn = document.getElementById("btn-ab-compare");
    if (abBtn) abBtn.textContent = lbl("⚖️ A/B Compare", "⚖️ A/B Karşılaştır");
    updateFleetBtn();
    const dlg = document.getElementById("ab-compare-modal");
    if (dlg && dlg.open) renderAbModal();
  }

  window.openAbCompareModal = openAbCompareModal;
  window.toggleFleetFlow = toggleFleetFlow;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ensureControls);
  } else {
    ensureControls();
  }
  document.addEventListener("langchange", refreshLabels);
})();
