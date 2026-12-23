/**
 * AI Ops Agent UI: autonomy switcher, live explainable insights, and one-click actions.
 * Insights arrive inside the 2 s WebSocket snapshot (`agent_insights`); the agent log is polled.
 */
(function () {
  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const locInsight = (ins) => (typeof window.translateInsight === "function" ? window.translateInsight(ins, isTr()) : ins);
  const locAgentText = (txt) => (typeof window.translateAgentText === "function" ? window.translateAgentText(txt, isTr()) : txt);
  const sevMap = () => (isTr()
    ? { critical: "KRİTİK", warning: "UYARI", info: "BİLGİ", ok: "SAĞLIKLI" }
    : { critical: "CRITICAL", warning: "WARNING", info: "INFO", ok: "HEALTHY" });
  const modeMap = () => (isTr()
    ? { off: "KAPALI", shadow: "GÖLGE", auto: "OTOPİLOT" }
    : { off: "OFF", shadow: "SHADOW", auto: "AUTO" });

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function isoTime(ts) {
    if (!ts) return "--";
    const d = new Date(ts);
    return Number.isNaN(d.getTime()) ? "--" : d.toLocaleTimeString();
  }

  function setActiveModeButtons(mode) {
    ["off", "shadow", "auto"].forEach((m) => {
      [`agent-mode-${m}`, `agent-strip-mode-${m}`].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.classList.toggle("active", m === mode);
      });
    });
    const modeLabel = modeMap()[mode] || String(mode).toUpperCase();
    const pill = document.getElementById("agent-mode-pill");
    if (pill) {
      pill.textContent = modeLabel;
      pill.className = `status-pill ${mode === "auto" ? "online" : mode === "off" ? "offline" : "online"}`;
    }
    const stripPill = document.getElementById("agent-strip-mode-pill");
    if (stripPill) {
      stripPill.textContent = modeLabel;
      stripPill.className = `badge agent-strip-mode-pill${mode === "auto" ? " active" : ""}`;
    }
  }

  function renderInsights(insights) {
    const list = document.getElementById("agent-insight-list");
    if (!list) return;
    if (!insights || insights.length === 0) {
      list.innerHTML = `<li class="agent-insight severity-ok"><strong>${escapeHtml(
        typeof t === "function" ? t("agent_waiting") : "Awaiting first control cycle…"
      )}</strong></li>`;
      return;
    }
    list.innerHTML = insights
      .map(locInsight)
      .map((ins) => {
        const action = ins.action
          ? `<button type="button" class="badge action-btn agent-apply-btn" data-id="${escapeHtml(ins.id)}" onclick="applyAgentInsight(this.dataset.id)">${escapeHtml(ins.action.label)}</button>`
          : "";
        const dismiss = `<button type="button" class="badge action-btn agent-dismiss-btn" data-id="${escapeHtml(ins.id)}" onclick="dismissAgentInsight(this.dataset.id)">${escapeHtml(typeof t === "function" ? t("agent_dismiss_btn") : "Dismiss")}</button>`;
        const evidence = Object.entries(ins.evidence || {})
          .slice(0, 4)
          .map(([k, v]) => escapeHtml(
            typeof window.translateEvidenceText === "function" ? window.translateEvidenceText(k, v, isTr()) : `${k}=${v}`
          ))
          .join(" · ");
        return `
          <li class="agent-insight severity-${escapeHtml(ins.severity)}">
            <div class="agent-insight-head">
              <span class="agent-sev-dot" aria-hidden="true"></span>
              <strong>${escapeHtml(ins.title)}</strong>
              <span class="agent-conf" title="${isTr() ? "Güven" : "Confidence"}">${Math.round((ins.confidence || 0) * 100)}%</span>
              <span class="badge agent-sev-badge">${sevMap()[ins.severity] || ins.severity}</span>
            </div>
            <p class="agent-rationale">${escapeHtml(ins.rationale)}</p>
            ${evidence ? `<p class="agent-evidence">${evidence}</p>` : ""}
            <div class="agent-insight-actions">${action}${dismiss}</div>
          </li>`;
      })
      .join("");
  }

  function updateActionsPill(cnt) {
    const actEl = document.getElementById("agent-strip-actions-pill");
    if (!actEl) return;
    const n = Number(cnt || 0);
    actEl.classList.remove("hidden");
    actEl.textContent = `\u2728 ${n} ${isTr() ? "Çözüm" : "Auto-Fixes"}`;
    actEl.style.opacity = n > 0 ? "1" : "0.78";
  }

  function renderAllocationReadout(snap) {
    const el = document.getElementById("agent-allocation-readout");
    const ovBtn = document.getElementById("btn-admin-override");
    const ovPill = document.getElementById("agent-strip-override-pill");
    const isOv = Boolean(snap.admin_override);
    if (ovPill) {
      ovPill.classList.remove("hidden");
      ovPill.textContent = isOv
        ? (isTr() ? "🔒 Son Söz: Yönetici" : "🔒 Final Say: Admin")
        : (isTr() ? "🤖 Kontrol: %100 AI" : "🤖 Control: 100% AI");
      ovPill.style.borderColor = isOv ? "var(--amber)" : "var(--teal)";
      ovPill.style.color = isOv ? "var(--amber)" : "var(--teal)";
    }
    if (ovBtn) {
      ovBtn.textContent = isOv
        ? (isTr() ? "🔓 AI'ya Devret" : "🔓 Release to AI")
        : (isTr() ? "🔒 Yönetici Kilidi" : "🔒 Admin Override");
      ovBtn.style.borderColor = isOv ? "var(--amber)" : "";
      ovBtn.style.color = isOv ? "var(--amber)" : "";
    }
    if (!el) return;
    const evses = snap.evses || [];
    const parts = evses.map((e) => {
      const id = String(e.evse_id).toUpperCase();
      if (e.status === "offline") return `${id} → ${isTr() ? "Çevrimdışı" : "Offline"}`;
      if (!e.connected_vehicle) return `${id} → ${isTr() ? "Boşta" : "Idle"}`;
      const lim = Number(e.allocated_limit_a || 0).toFixed(1);
      const kw = Number(e.power_kw || 0).toFixed(1);
      return `${id} → ${lim} A (${kw} kW)`;
    });
    const totalA = Number(snap.managed_total_a || 0).toFixed(1);
    const maxA = Number(snap.effective_feeder_limit_a || snap.feeder_limit_a || 100).toFixed(0);
    const head = isOv
      ? (isTr() ? `🔒 Son Söz Yönetici (${totalA}/${maxA} A):` : `🔒 Admin Final Say (${totalA}/${maxA} A):`)
      : (isTr() ? `🤖 AI Şarj Dağıtımı (${totalA}/${maxA} A):` : `🤖 AI Charge Plan (${totalA}/${maxA} A):`);
    el.textContent = `${head} ${parts.join(" · ")}`;
    el.style.color = isOv ? "var(--amber)" : "var(--teal)";
  }

  function renderAgentPanel(snap) {
    if (!snap) return;
    if (typeof window.updateFabStatus === "function") window.updateFabStatus(snap);
    if (snap.agent_apply_count != null) updateActionsPill(snap.agent_apply_count);
    renderAllocationReadout(snap);
    const mode = snap.agent_mode || "shadow";
    const insights = (snap.agent_insights || []).map(locInsight);
    const top = insights[0];
    const signature = JSON.stringify([mode, snap.agent_cap_a, insights.map((i) => `${i.id}:${i.title}`)]);
    setActiveModeButtons(mode);

    const capPill = document.getElementById("agent-cap-pill");
    if (capPill) {
      const capLbl = isTr() ? "Filo limiti" : "Fleet cap";
      capPill.textContent =
        snap.agent_cap_a != null ? `${capLbl}: ${Number(snap.agent_cap_a).toFixed(1)} A` : `${capLbl}: —`;
      capPill.style.color = snap.agent_cap_a != null ? "var(--amber)" : "";
    }
    const confPill = document.getElementById("agent-confidence-pill");
    if (confPill) confPill.textContent = top ? `${isTr() ? "Güven" : "Confidence"} ${Math.round((top.confidence || 0) * 100)}%` : "—";

    const verdict = document.getElementById("agent-strip-verdict");
    if (verdict) {
      const evSummary = (snap.evses || [])
        .filter((e) => e.connected_vehicle && e.status !== "offline")
        .map((e) => `${String(e.evse_id).toUpperCase()} ${Number(e.current_a || 0).toFixed(0)}A`)
        .join(" · ");
      const tot = Number(snap.managed_total_a || 0).toFixed(1);
      const lim = Number(snap.effective_feeder_limit_a || snap.feeder_limit_a || 100).toFixed(0);
      const margin = snap.safety_margin_a != null ? Number(snap.safety_margin_a) : 1.0;
      const validCap = Math.max(6, Math.round(Number(snap.feeder_limit_a || 100) - margin));
      const prefix = top ? `${sevMap()[top.severity] || ""}` : (isTr() ? "SAĞLIKLI" : "HEALTHY");
      const detail = top && top.severity !== "ok"
        ? top.title
        : (evSummary ? `${evSummary} (${tot}/${lim} A · ≤ ${validCap} A OK)` : (top ? top.title : "—"));
      verdict.textContent = `${prefix} · ${detail}`;
      verdict.className = `agent-strip-verdict sev-${top ? top.severity : "ok"}`;
    }

    if (window._agentSig === signature) return;
    window._agentSig = signature;
    const narrative = document.getElementById("agent-narrative");
    if (narrative && top) narrative.textContent = `${top.title} — ${top.rationale}`;
    renderInsights(insights);
  }

  async function refreshAgentLog() {
    const list = document.getElementById("agent-log-list");
    if (!list || (typeof window.fetch !== "function")) return;
    try {
      const [logRes, stRes] = await Promise.all([fetch("/api/agent/log"), fetch("/api/agent/status")]);
      if (stRes.ok) {
        const st = await stRes.json();
        window._llmNarrationEnabled = Boolean(st.llm_narration);
        const llmEl = document.getElementById("ai-fab-llm");
        if (llmEl) llmEl.classList.toggle("hidden", !window._llmNarrationEnabled);
        updateActionsPill(st.apply_count);
      }
      if (!logRes.ok) return;
      const data = await logRes.json();
      const entries = data.log || [];
      list.innerHTML = entries.length
        ? entries
            .slice(0, 8)
            .map((e) => `<li><span>${isoTime(e.timestamp)}</span> <strong>${escapeHtml(e.kind)}</strong> ${escapeHtml(
              typeof window.translateAgentLog === "function" ? window.translateAgentLog(e.message, isTr()) : e.message
            )}</li>`)
            .join("")
        : `<li>${escapeHtml(typeof t === "function" ? t("agent_no_log") : "No agent decisions yet.")}</li>`;
    } catch (err) {
      /* offline demo silently ignores */
    }
  }

  async function postAgent(url, payload) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload === undefined ? undefined : JSON.stringify(payload),
    });
  }

  async function setAgentMode(mode) {
    const res = await postAgent("/api/agent/autonomy", { mode });
    if (res.ok && typeof showActionToast === "function") showActionToast(`${isTr() ? "AI Ajanı modu" : "AI Ops Agent mode"}: ${modeMap()[mode] || String(mode).toUpperCase()}`);
    window._agentSig = null;
    refreshAgentLog();
  }

  async function runAgentAnalysis() {
    const res = await postAgent("/api/agent/run");
    if (res.ok) {
      const data = await res.json();
      const top = (data.insights || [])[0];
      if (typeof showActionToast === "function") showActionToast(top ? `AI: ${locInsight(top).title}` : (isTr() ? "AI analizi tamamlandı" : "AI analysis complete"));
      if (top) renderInsights(data.insights);
    }
    refreshAgentLog();
  }

  async function applyAgentInsight(insightId) {
    const res = await postAgent("/api/agent/apply", { insight_id: insightId });
    if (res.ok) {
      const data = await res.json();
      const outcome = data.outcome || {};
      const suffix =
        outcome.success === true
          ? ` · ${isTr() ? "boş kapasite" : "headroom"} ${Number(outcome.headroom_before_a || 0).toFixed(1)}→${Number(outcome.headroom_after_a || 0).toFixed(1)} A`
          : "";
      if (typeof showActionToast === "function") showActionToast(`${isTr() ? "Uygulandı" : "Applied"}: ${locAgentText(data.action)}${suffix}`);
      if (typeof refreshAgentMemory === "function") refreshAgentMemory(true);
    } else {
      const body = await res.json().catch(() => ({}));
      if (typeof showActionToast === "function") showActionToast(`${isTr() ? "Reddedildi" : "Rejected"}: ${body.detail || (isTr() ? "güvenlik kuralı" : "guardrail")}`);
    }
    refreshAgentLog();
  }

  async function dismissAgentInsight(insightId) {
    const res = await postAgent("/api/agent/dismiss", { insight_id: insightId });
    if (res.ok) {
      if (typeof showActionToast === "function") {
        showActionToast(typeof t === "function" ? t("agent_dismissed") : `Dismissed: ${insightId}`);
      }
      if (typeof refreshAgentMemory === "function") refreshAgentMemory(true);
    } else if (typeof showActionToast === "function") {
      showActionToast(typeof t === "function" ? t("agent_dismiss_fail") : "Could not record the dismissal");
    }
    window._agentSig = null;
    refreshAgentLog();
  }

  async function releaseAgentCap() {
    const res = await postAgent("/api/agent/cap", { cap_a: null });
    if (res.ok && typeof showActionToast === "function") showActionToast(isTr() ? "Ajan filo sınırı serbest bırakıldı" : "Agent fleet cap released");
    window._agentSig = null;
    refreshAgentLog();
  }

  window.renderAgentPanel = renderAgentPanel;
  window.setAgentMode = setAgentMode;
  window.runAgentAnalysis = runAgentAnalysis;
  window.applyAgentInsight = applyAgentInsight;
  window.dismissAgentInsight = dismissAgentInsight;
  window.releaseAgentCap = releaseAgentCap;
  window.refreshAgentLog = refreshAgentLog;

  document.addEventListener("DOMContentLoaded", () => {
    refreshAgentLog();
    setInterval(refreshAgentLog, 8000);
  });
})();
