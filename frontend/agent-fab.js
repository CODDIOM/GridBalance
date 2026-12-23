/**
 * Floating bottom-right AI Copilot bubble + slide-up drawer so operators can ask
 * questions and run confirmed commands from any tab without losing context.
 */
(function () {
  const CHAT_KEY = "gridbalance-agent-chat";
  let isOpen = false;
  let skipSync = false;

  const esc = (v) =>
    String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const lbl = (en, tr) => (isTr() ? tr : en);

  function loadTurns() {
    try {
      const raw = JSON.parse(localStorage.getItem(CHAT_KEY) || "[]");
      return Array.isArray(raw) ? raw.slice(-8) : [];
    } catch (_) {
      return [];
    }
  }

  const SPARK_SVG = `<svg class="ai-fab-svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3Z"/></svg>`;

  function build() {
    if (document.getElementById("ai-fab-btn")) return;
    const btn = document.createElement("button");
    btn.id = "ai-fab-btn";
    btn.type = "button";
    btn.className = "ai-fab-btn";
    btn.setAttribute("aria-label", "Open AI Copilot");
    btn.setAttribute("title", "AI Copilot");
    btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = `<span class="ai-fab-icon" aria-hidden="true">${SPARK_SVG}</span><span class="ai-fab-label">AI</span><span id="ai-fab-dot" class="ai-fab-dot sev-ok" aria-hidden="true"></span>`;
    btn.addEventListener("click", () => toggleDrawer());

    const drawer = document.createElement("section");
    drawer.id = "ai-fab-drawer";
    drawer.className = "ai-fab-drawer hidden";
    drawer.setAttribute("aria-label", "Quick AI Copilot");
    drawer.innerHTML = `
      <header class="ai-fab-head">
        <span class="ai-fab-title">${SPARK_SVG}<strong id="ai-fab-title-txt"></strong></span>
        <span id="ai-fab-llm" class="badge ai-llm-pill hidden">✨ gpt-4o-mini</span>
        <span id="ai-fab-mode" class="badge">AUTO</span>
        <button type="button" id="ai-fab-clear" class="badge action-btn" title="Clear"></button>
        <button type="button" id="ai-fab-close" class="ai-fab-close" aria-label="Close">&times;</button>
      </header>
      <div id="ai-fab-status" class="ai-fab-status"></div>
      <div id="ai-fab-messages" class="ai-fab-messages" tabindex="0" aria-live="polite"></div>
      <div id="ai-fab-chips" class="ai-fab-chips"></div>
      <form id="ai-fab-form" class="ai-fab-form">
        <input id="ai-fab-input" type="text" autocomplete="off" maxlength="400" />
        <button id="ai-fab-send" type="submit" class="badge action-btn"></button>
      </form>`;
    document.body.append(btn, drawer);

    const fabClose = document.getElementById("ai-fab-close");
    if (fabClose) fabClose.addEventListener("click", () => toggleDrawer(false));
    const fabClear = document.getElementById("ai-fab-clear");
    if (fabClear) fabClear.addEventListener("click", (ev) => {
      if (typeof window.clearAgentChat === "function") window.clearAgentChat(ev);
      syncHistory();
    });
    const fabForm = document.getElementById("ai-fab-form");
    if (fabForm) fabForm.addEventListener("submit", submitFab);
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && isOpen) toggleDrawer(false);
    });
    syncLabels();
    syncHistory();
  }

  function syncLabels() {
    const title = document.getElementById("ai-fab-title-txt");
    if (title) title.textContent = lbl("AI Copilot", "AI Asistan");
    const clr = document.getElementById("ai-fab-clear");
    if (clr) clr.textContent = lbl("Clear", "Temizle");
    const inp = document.getElementById("ai-fab-input");
    if (inp) inp.placeholder = lbl("Ask anything about grid, EVs or plan…", "Şebeke, araçlar veya plan hakkında sorun…");
    const send = document.getElementById("ai-fab-send");
    if (send) send.textContent = lbl("Ask", "Sor");

    const chips = document.getElementById("ai-fab-chips");
    if (chips) {
      const qs = isTr()
        ? [
            ["Boşluk?", "Şu anda ne kadar boşluk var?"],
            ["Neden?", "Bu öneri neden yapılıyor?"],
            ["Gece planı", "Gece boyu şarj planı nedir?"],
            ["Planı uygula", "planı uygula"],
          ]
        : [
            ["Headroom?", "How much headroom do we have right now?"],
            ["Why?", "Why is this recommended?"],
            ["Overnight plan", "When should the EVs charge overnight?"],
            ["Apply plan", "apply plan"],
          ];
      chips.innerHTML = qs
        .map(([short, full]) => `<button type="button" class="badge agent-chip" data-q="${esc(full)}">${esc(short)}</button>`)
        .join("");
      chips.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => askFromFab(b.dataset.q)));
    }
  }

  function toggleDrawer(force) {
    isOpen = typeof force === "boolean" ? force : !isOpen;
    const drawer = document.getElementById("ai-fab-drawer");
    const btn = document.getElementById("ai-fab-btn");
    if (drawer) drawer.classList.toggle("hidden", !isOpen);
    if (btn) {
      btn.classList.toggle("open", isOpen);
      btn.setAttribute("aria-expanded", String(isOpen));
    }
    if (isOpen) {
      syncLabels();
      syncHistory();
      setTimeout(() => document.getElementById("ai-fab-input")?.focus(), 40);
    }
  }

  function appendLiveActions(box, data, question) {
    const f = data.facts || {};
    const cmd = f.copilot_cmd;
    const insId = f.insight_id;
    let actionHtml = "";
    if (cmd && data.requires_confirmation) {
      actionHtml = `<div class="agent-copilot-actions"><button type="button" class="badge action-btn agent-apply-btn" data-cmd-q="${esc(question)}">${esc(lbl("Confirm & Execute", "Onayla ve Uygula"))}</button></div>`;
    } else if (insId && f.has_action !== false) {
      actionHtml = `<div class="agent-copilot-actions"><button type="button" class="badge action-btn agent-apply-btn" data-id="${esc(insId)}" onclick="applyAgentInsight(this.dataset.id)">${esc(lbl("Apply", "Uygula"))}</button></div>`;
    }
    const displayTxt = data.polished || data.answer;
    const llmTag = data.llm ? `<span class="badge ai-llm-pill">✨ gpt-4o-mini</span>` : "";
    const turn = document.createElement("div");
    turn.className = "agent-turn";
    turn.innerHTML = `${question ? `<div class="agent-bubble agent-bubble-user">${esc(question)}</div>` : ""}
      <div class="agent-bubble agent-bubble-agent">
        <p class="agent-answer-text">${esc(displayTxt)}</p>
        <div class="agent-answer-meta"><span class="badge">${esc(data.intent)} · ${Math.round((data.confidence || 0) * 100)}%</span>${llmTag}</div>
        ${actionHtml}
      </div>`;
    box.appendChild(turn);
    const confirmBtn = turn.querySelector("[data-cmd-q]");
    if (confirmBtn) {
      confirmBtn.addEventListener("click", async () => {
        if (typeof window.confirmCopilotCommand === "function") await window.confirmCopilotCommand(confirmBtn.dataset.cmdQ);
        else await askFromFab(confirmBtn.dataset.cmdQ, true);
      });
    }
    while (box.children.length > 8) box.removeChild(box.firstElementChild);
    box.scrollTop = box.scrollHeight;
  }

  function syncHistory() {
    const box = document.getElementById("ai-fab-messages");
    if (!box) return;
    const turns = loadTurns();
    if (!turns.length) {
      box.innerHTML = `<p class="ai-fab-empty">${esc(lbl("Ask about feeder capacity, tariff savings, charger status, or run 'apply plan'.", "Şebeke kapasitesi, tarife tasarrufu, şarj durumu sorun veya 'planı uygula' yazın."))}</p>`;
      return;
    }
    box.innerHTML = turns
      .map((item) => `<div class="agent-turn"><div class="agent-bubble agent-bubble-user">${esc(item.q)}</div><div class="agent-bubble agent-bubble-agent"><p class="agent-answer-text">${esc(item.a)}</p></div></div>`)
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  async function askFromFab(question, allowActions = false) {
    if (!question || !String(question).trim()) return;
    try {
      const res = await fetch("/api/agent/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: String(question), allow_actions: Boolean(allowActions) }),
      });
      if (!res.ok) throw new Error("ask failed");
      const data = await res.json();
      skipSync = true;
      try {
        if (typeof window.renderCopilot === "function") window.renderCopilot(data, allowActions ? "" : String(question));
      } finally {
        skipSync = false;
      }
      const box = document.getElementById("ai-fab-messages");
      if (box) {
        if (box.querySelector(".ai-fab-empty")) box.innerHTML = "";
        appendLiveActions(box, data, allowActions ? "" : String(question));
      }
      if (allowActions && typeof showActionToast === "function") showActionToast(data.answer || lbl("Executed", "Uygulandı"));
      if (allowActions && typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
    } catch (_) {
      const box = document.getElementById("ai-fab-messages");
      if (box) box.innerHTML += `<p class="ai-fab-empty">${esc(lbl("Copilot unavailable.", "Asistana ulaşılamıyor."))}</p>`;
    }
  }

  function submitFab(ev) {
    ev.preventDefault();
    const inp = document.getElementById("ai-fab-input");
    if (!inp || !inp.value.trim()) return;
    const q = inp.value.trim();
    inp.value = "";
    askFromFab(q);
  }

  function updateFabStatus(snap) {
    if (!snap) return;
    const top = (snap.agent_insights || [])[0];
    const mode = snap.agent_mode || "shadow";
    const modeEl = document.getElementById("ai-fab-mode");
    if (modeEl) {
      const mMap = isTr() ? { off: "KAPALI", shadow: "GÖLGE", auto: "OTOPİLOT" } : { off: "OFF", shadow: "SHADOW", auto: "AUTO" };
      modeEl.textContent = mMap[mode] || String(mode).toUpperCase();
    }
    const dot = document.getElementById("ai-fab-dot");
    if (dot) dot.className = `ai-fab-dot sev-${top ? top.severity : "ok"}`;
    const llmEl = document.getElementById("ai-fab-llm");
    if (llmEl) llmEl.classList.toggle("hidden", !(window._llmNarrationEnabled));
    const st = document.getElementById("ai-fab-status");
    const topTitle = top && typeof window.translateInsight === "function" ? window.translateInsight(top, isTr()).title : top && top.title;
    if (st) st.textContent = topTitle || lbl("Feeder telemetry live", "Şebeke telemetrisi canlı");
  }

  window._syncFabChat = () => { if (!skipSync && !document.querySelector("#ai-fab-messages .agent-copilot-actions")) syncHistory(); };
  window._syncFabLabels = syncLabels;
  async function diagnoseWithAi(topic = "ocpp", alertIdx = null) {
    toggleDrawer(true);
    try { await fetch("/api/agent/run", { method: "POST" }); } catch (_) {}
    if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
    const s = window._lastSnapshot || {};
    const logs = window._ocppLogsCache || [];
    const alertObj = typeof alertIdx === "number" ? (s.alerts || [])[alertIdx] : null;
    const healed = logs.filter((l) => l.payload && l.payload.healed_by === "ai-agent").length;
    const faults = logs.filter((l) => /Fault|Inoperative|Reject|Security/i.test(`${l.action} ${JSON.stringify(l.payload || {})}`)).length;
    const offlineIds = (s.evses || []).filter((e) => e.status === "offline").map((e) => e.evse_id);
    const pausedIds = (s.evses || []).filter((e) => e.status === "paused_by_lb").map((e) => e.evse_id);
    let q = lbl("Why is this recommended?", "Bu öneri neden yapılıyor?");
    if (offlineIds.length || (alertObj && /fault|offline|lwt/i.test(`${alertObj.source} ${alertObj.message}`))) {
      q = lbl("Are all chargers online?", "Tüm şarj cihazları çevrimiçi mi?");
    } else if (alertObj && /volt/i.test(alertObj.message)) {
      q = lbl("What is the headroom right now?", "Şu an ne kadar boşluk var?");
    }
    const alertMsg = alertObj && typeof window.translateAlert === "function" ? window.translateAlert(alertObj.message, isTr()) : alertObj && alertObj.message;
    const diagSummary = alertObj
      ? `[${alertObj.source}] ${alertMsg}`
      : lbl(
          `OCPP Scan (${logs.length} frames): ${faults} fault/sec frame(s), ${healed} AI auto-healed, offline: ${offlineIds.join(",") || "none"}, 6A-queued: ${pausedIds.join(",") || "none"}.`,
          `OCPP Tarama (${logs.length} çerçeve): ${faults} hata/güvenlik, ${healed} AI otomatik çözüm, çevrimdışı: ${offlineIds.join(",") || "yok"}, 6A sıra: ${pausedIds.join(",") || "yok"}.`
        );
    const box = document.getElementById("ai-fab-messages");
    if (box) {
      if (box.querySelector(".ai-fab-empty")) box.innerHTML = "";
      const note = document.createElement("div");
      note.className = "agent-turn";
      note.innerHTML = `<div class="agent-bubble agent-bubble-agent"><p class="agent-answer-text"><strong>${esc(lbl("Live Scan", "Canlı Tarama"))}:</strong> ${esc(diagSummary)}</p></div>`;
      box.appendChild(note);
    }
    await askFromFab(q);
  }

  window.updateFabStatus = updateFabStatus;
  window.toggleAiFab = toggleDrawer;
  window.diagnoseWithAi = diagnoseWithAi;
  window.askAiFab = (q, allow = false) => { toggleDrawer(true); askFromFab(q, allow); };

  document.addEventListener("DOMContentLoaded", build);
})();
