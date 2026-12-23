/**
 * AI Ops Agent "lab": read-only what-if sandbox, self-calibrating outcome memory, and the
 * deterministic natural-language copilot. Talks to `/api/agent/whatif|memory|ask` so the same
 * code drives both the FastAPI backend and the static GitHub Pages demo.
 */
(function () {
  let initialised = false;
  let lastMemoryFetch = 0;
  let lastWhatIf = null;

  // The conversation survives a page reload; only the question and the answer text are stored.
  const CHAT_KEY = "gridbalance-agent-chat";
  const CHAT_LIMIT = 8;

  const esc = (v) =>
    String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  const amp = (v) => `${Number(v || 0).toFixed(1)} A`;
  const signedAmp = (v) => `${Number(v || 0) >= 0 ? "+" : ""}${Number(v || 0).toFixed(1)} A`;
  const tOr = (key, fallback) => (typeof t === "function" ? t(key) : fallback);
  const isTrLab = () => typeof t === "function" && t("lang_code") === "tr";
  const locNote = (txt) => (typeof window.translateAgentText === "function" ? window.translateAgentText(txt, isTrLab()) : txt);

  function syncAgentLabLabels() {
    const cap = document.getElementById("agent-whatif-cap");
    const capLabel = document.getElementById("agent-whatif-cap-label");
    if (cap && capLabel) capLabel.textContent = amp(cap.value);
    const bess = document.getElementById("agent-whatif-bess");
    const bessLabel = document.getElementById("agent-whatif-bess-label");
    if (bess && bessLabel) bessLabel.textContent = `${Number(bess.value).toFixed(0)} A`;
  }

  function seedFromSnapshot(snap) {
    const cap = document.getElementById("agent-whatif-cap");
    if (cap && snap.agent_cap_a != null) cap.value = String(snap.agent_cap_a);
    const mode = document.getElementById("agent-whatif-mode");
    if (mode && snap.allocation_mode) mode.value = snap.allocation_mode;
    const bess = document.getElementById("agent-whatif-bess");
    if (bess && snap.bess_discharge_a != null) bess.value = String(Math.round(snap.bess_discharge_a));
    syncAgentLabLabels();
  }

  function renderWhatIf(result) {
    const box = document.getElementById("agent-whatif-result");
    const badge = document.getElementById("agent-whatif-verdict");
    if (!box) return;
    const verdict = String(result.verdict || "safe");
    if (badge) {
      badge.textContent = tOr(`verdict_${verdict}`, String(verdict).toUpperCase());
      badge.className = `badge agent-verdict-badge verdict-${esc(verdict)}`;
    }
    const after = result.after || {};
    const delta = result.delta || {};
    const stats = [
      [isTrLab() ? "Toplam" : "Total", amp(after.total_a)],
      [isTrLab() ? "Boş kapasite" : "Headroom", amp(after.headroom_a)],
      [isTrLab() ? "Dengesizlik" : "Imbalance", amp(after.phase_imbalance_a)],
      [`Δ ${isTrLab() ? "Maliyet/sa" : "Cost/h"}`, `${Number(delta.cost_tl_per_hour || 0).toFixed(2)} TL`],
    ];
    const notes = (result.notes || []).map((n) => `<li>${esc(locNote(n))}</li>`).join("");
    const moved = (result.per_evse || []).filter((e) => Math.abs(e.delta_a) >= 0.1).slice(0, 4);
    const rows = moved
      .map(
        (e) =>
          `<li><code>${esc(e.evse_id)}</code> ${amp(e.before_a)} → <strong>${amp(e.after_a)}</strong></li>`
      )
      .join("");
    lastWhatIf = result;
    const cap = result.scenario ? result.scenario.cap_a : null;
    const applyBtn =
      result.feasible && cap != null
        ? `<button type="button" class="badge action-btn agent-whatif-apply" onclick="applyWhatIfCap()">${esc(
            tOr("agent_whatif_apply", "Apply fleet cap")
          )} · ${amp(cap)}</button>`
        : "";
    box.innerHTML = `
      <div class="agent-whatif-stats">
        ${stats.map(([k, v]) => `<span><em>${esc(k)}</em><strong>${esc(v)}</strong></span>`).join("")}
      </div>
      ${notes ? `<ul class="agent-whatif-notes">${notes}</ul>` : ""}
      ${rows ? `<ul class="agent-whatif-evse">${rows}</ul>` : ""}
      ${applyBtn}`;
  }

  async function applyWhatIfCap() {
    const cap = lastWhatIf && lastWhatIf.scenario ? lastWhatIf.scenario.cap_a : null;
    if (cap == null) return;
    try {
      const res = await fetch("/api/agent/cap", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cap_a: Number(cap) }),
      });
      if (!res.ok) throw new Error("cap rejected");
      const data = await res.json();
      if (typeof showActionToast === "function") {
        showActionToast(`${tOr("agent_whatif_applied", "Fleet cap applied")}: ${amp(data.fleet_cap_a)}`);
      }
      window._agentSig = null;
      if (typeof refreshAgentLog === "function") refreshAgentLog();
      if (typeof refreshAgentMemory === "function") refreshAgentMemory(true);
    } catch (err) {
      if (typeof showActionToast === "function") {
        showActionToast(tOr("agent_whatif_apply_fail", "Could not apply the fleet cap"));
      }
    }
  }

  async function runAgentWhatIf() {
    const cap = document.getElementById("agent-whatif-cap");
    const bess = document.getElementById("agent-whatif-bess");
    const mode = document.getElementById("agent-whatif-mode");
    const rebalance = document.getElementById("agent-whatif-rebalance");
    const payload = {
      cap_a: cap ? Number(cap.value) : null,
      bess_discharge_a: bess ? Number(bess.value) : null,
      allocation_mode: mode ? mode.value : null,
      rebalance_phases: Boolean(rebalance && rebalance.checked),
    };
    try {
      const res = await fetch("/api/agent/whatif", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("simulation failed");
      const data = await res.json();
      renderWhatIf(data);
      if (typeof showActionToast === "function") {
        showActionToast(`What-if: ${tOr(`verdict_${data.verdict}`, String(data.verdict).toUpperCase())} · ${amp(data.after?.total_a)}`);
      }
    } catch (err) {
      if (typeof showActionToast === "function") showActionToast(tOr("whatif_unavailable", "What-if simulation unavailable"));
    }
  }

  function renderMemory(data) {
    const list = document.getElementById("agent-memory-list");
    if (!list) return;
    const rules = (data && data.rules) || [];
    if (!rules.length) {
      list.innerHTML = `<p class="agent-lab-hint">${esc(
        tOr("agent_memory_empty", "No applied actions yet — confidence starts at each rule's static prior.")
      )}</p>`;
      return;
    }
    const overall = data.overall_success_rate;
    const head = `<div class="agent-memory-head">
      <span>${esc(tOr("agent_outcome_success", "success rate"))}</span>
      <strong>${overall == null ? "—" : isTrLab() ? `%${Math.round(overall * 100)} (${data.total_outcomes} kayıt)` : `${Math.round(overall * 100)}% of ${data.total_outcomes}`}</strong>
    </div>`;
    const rows = rules
      .map((r) => {
        const pct = r.success_rate == null ? 0 : Math.round(r.success_rate * 100);
        return `<div class="agent-memory-row">
          <code>${esc(r.rule_id)}</code>
          <span class="agent-memory-bar"><i style="width:${pct}%"></i></span>
          <span class="agent-memory-pct">${pct}% · n=${r.samples}${r.trusted ? "" : isTrLab() ? " (önsel)" : " (prior)"}</span>
        </div>`;
      })
      .join("");
    const recentRows = (data.recent || []).slice(0, 5);
    const recent = recentRows.length
      ? `<div class="agent-memory-recent">
          <span class="agent-memory-recent-title">${esc(tOr("agent_memory_recent", "Recent outcomes"))}</span>
          <ul>${recentRows
            .map((o) => {
              const delta = Number(o.headroom_after_a || 0) - Number(o.headroom_before_a || 0);
              return `<li class="${o.success ? "ok" : "warn"}"><code>${esc(o.insight_id)}</code><span>${
                o.success ? "✓" : "✗"
              } ${esc(signedAmp(delta))} · ${esc(o.action_kind || "")}</span></li>`;
            })
            .join("")}</ul>
        </div>`
      : "";
    list.innerHTML = `${head}${rows}${recent}`;
  }

  async function clearAgentMemory(ev) {
    if (ev && typeof ev.preventDefault === "function") ev.preventDefault();
    const button = document.getElementById("btn-agent-memory-clear");
    if (button) button.disabled = true;
    try {
      const res = await fetch("/api/agent/memory", { method: "DELETE" });
      if (!res.ok) throw new Error("clear failed");
      lastMemoryFetch = 0;
      await refreshAgentMemory(true);
      if (typeof showActionToast === "function") {
        showActionToast(tOr("agent_memory_cleared", "Outcome memory cleared"));
      }
    } catch (err) {
      if (typeof showActionToast === "function") {
        showActionToast(tOr("agent_memory_clear_fail", "Could not clear outcome memory"));
      }
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function refreshAgentMemory(force) {
    const list = document.getElementById("agent-memory-list");
    if (!list || typeof fetch !== "function") return;
    const now = Date.now();
    if (!force && now - lastMemoryFetch < 12000) return;
    lastMemoryFetch = now;
    try {
      const res = await fetch("/api/agent/memory");
      if (!res.ok) return;
      renderMemory(await res.json());
    } catch (err) {
      /* demo/offline: ignore */
    }
  }

  let lastSuggestions = [];
  const TR_SUGGESTIONS = [
    "Şu anda ne kadar boşluk var?",
    "Bu öneri neden yapılıyor?",
    "Gece boyu şarj planı nedir?",
    "Planı uygula",
  ];

  function renderSuggestions(list) {
    if (Array.isArray(list) && list.length) lastSuggestions = list;
    const box = document.getElementById("agent-copilot-suggestions");
    const items = tOr("lang_code", "en") === "tr" ? TR_SUGGESTIONS : lastSuggestions;
    if (!box || !Array.isArray(items) || !items.length) return;
    box.innerHTML = items
      .slice(0, 4)
      .map(
        (q) =>
          `<button type="button" class="badge agent-chip" onclick="askAgentCopilot(null, '${esc(q).replace(/'/g, "&#39;")}')">${esc(q)}</button>`
      )
      .join("");
  }

  function scrollChatToBottom() {
    const chat = document.querySelector("#ai-agent-card .agent-chat");
    if (chat) chat.scrollTop = chat.scrollHeight;
  }

  function loadChat() {
    try {
      const raw = JSON.parse(localStorage.getItem(CHAT_KEY) || "[]");
      return Array.isArray(raw) ? raw.slice(-CHAT_LIMIT) : [];
    } catch (err) {
      return [];
    }
  }

  function saveChat(turn) {
    try {
      const turns = loadChat();
      turns.push(turn);
      localStorage.setItem(CHAT_KEY, JSON.stringify(turns.slice(-CHAT_LIMIT)));
    } catch (err) {
      /* private mode or a full quota: the chat still works for this page view */
    }
  }

  function clearAgentChat(ev) {
    if (ev && typeof ev.preventDefault === "function") ev.preventDefault();
    try {
      localStorage.removeItem(CHAT_KEY);
    } catch (err) {
      /* ignore storage failures */
    }
    const box = document.getElementById("agent-copilot-answer");
    if (box) {
      box.innerHTML = "";
      delete box.dataset.turns;
    }
    if (typeof window._syncFabChat === "function") window._syncFabChat();
    if (typeof showActionToast === "function") {
      showActionToast(tOr("agent_chat_cleared", "Conversation cleared"));
    }
  }

  function restoreChat() {
    const box = document.getElementById("agent-copilot-answer");
    const turns = loadChat();
    if (!box || turns.length === 0) return;
    box.innerHTML = "";
    box.dataset.turns = "1";
    turns.forEach((turn) => {
      const el = document.createElement("div");
      el.className = "agent-turn agent-turn-restored";
      el.innerHTML = `
        <div class="agent-bubble agent-bubble-user">${esc(turn.q)}</div>
        <div class="agent-bubble agent-bubble-agent">
          <p class="agent-answer-text">${esc(turn.a)}</p>
        </div>`;
      box.appendChild(el);
    });
    scrollChatToBottom();
  }

  function renderCopilot(data, question) {
    const box = document.getElementById("agent-copilot-answer");
    if (!box) return;
    // The first answer replaces the idle hint; later answers are appended as chat turns.
    if (box.dataset.turns !== "1") {
      box.innerHTML = "";
      box.dataset.turns = "1";
    }
    const fmtFact = (v) => {
      if (!Array.isArray(v)) return String(v);
      if (!v.length) return "none";
      return v.map((item) => (item && typeof item === "object" ? (item.evse_id || item.rule_id || item.id || JSON.stringify(item)) : item)).join("/");
    };
    const facts = Object.entries(data.facts || {})
      .filter(([, v]) => v !== null && v !== undefined && (typeof v !== "object" || Array.isArray(v)))
      .slice(0, 4)
      .map(([k, v]) => `<span class="agent-fact"><em>${esc(k)}</em>${esc(fmtFact(v))}</span>`)
      .join("");
    const insightId = (data.facts || {}).insight_id;
    const actionable = (data.facts || {}).has_action !== false;
    const copilotCmd = (data.facts || {}).copilot_cmd;
    let actions = "";
    if (copilotCmd && data.requires_confirmation) {
      actions = `<div class="agent-copilot-actions"><button type="button" class="badge action-btn agent-apply-btn" data-q="${esc(question || "")}" onclick="confirmCopilotCommand(this.dataset.q)">${esc(tOr("agent_confirm_cmd", "Confirm & Execute"))}</button></div>`;
    } else if (insightId && actionable) {
      actions = `<div class="agent-copilot-actions">
          <button type="button" class="badge action-btn agent-apply-btn" onclick="applyAgentInsight('${esc(
            insightId
          )}')">${esc(tOr("agent_apply_btn", "Apply"))}</button>
          <button type="button" class="badge action-btn agent-dismiss-btn" onclick="dismissAgentInsight('${esc(
            insightId
          )}')">${esc(tOr("agent_dismiss_btn", "Dismiss"))}</button>
        </div>`;
    }
    const displayTxt = data.polished || data.answer || "";
    const llmTag = data.llm ? `<span class="badge ai-llm-pill">✨ gpt-4o-mini</span>` : "";
    const asked = question ? `<div class="agent-bubble agent-bubble-user">${esc(question)}</div>` : "";
    const turn = document.createElement("div");
    turn.className = "agent-turn";
    turn.innerHTML = `${asked}
      <div class="agent-bubble agent-bubble-agent">
        <p class="agent-answer-text">${esc(displayTxt)}</p>
        <div class="agent-answer-meta">
          <span class="badge">${esc(data.intent)} · ${Math.round((data.confidence || 0) * 100)}%</span>
          ${llmTag}${facts}
        </div>
        ${actions}
      </div>`;
    box.appendChild(turn);
    while (box.children.length > CHAT_LIMIT) box.removeChild(box.firstElementChild);
    saveChat({ q: String(question || ""), a: String(displayTxt || "") });
    if (typeof window._syncFabChat === "function") window._syncFabChat();
    scrollChatToBottom();
    if (data.suggestions) renderSuggestions(data.suggestions);
  }

  async function confirmCopilotCommand(question) {
    if (!question) return;
    const res = await fetch("/api/agent/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: String(question), allow_actions: true }),
    });
    if (res.ok) {
      const data = await res.json();
      renderCopilot(data, "");
      if (typeof showActionToast === "function") showActionToast(data.answer || (isTrLab() ? "Uygulandı" : "Executed"));
      if (typeof refreshAgentLog === "function") refreshAgentLog();
      if (typeof refreshSnapshotNow === "function") await refreshSnapshotNow();
      if (window.IS_STATIC_PAGES && typeof window.updateDashboard === "function" && typeof window.stepDemo === "function") {
        window.updateDashboard(window.stepDemo());
      }
    }
  }

  async function askAgentCopilot(ev, preset) {
    if (ev && typeof ev.preventDefault === "function") ev.preventDefault();
    const input = document.getElementById("agent-copilot-input");
    const question = preset || (input ? input.value : "");
    if (!question || !String(question).trim()) return;
    if (input && !preset) input.value = "";
    try {
      const res = await fetch("/api/agent/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: String(question) }),
      });
      if (!res.ok) throw new Error("ask failed");
      renderCopilot(await res.json(), String(question));
    } catch (err) {
      const box = document.getElementById("agent-copilot-answer");
      if (box) box.innerHTML = `<p class="agent-lab-hint">${esc(tOr("copilot_offline", "Copilot unavailable — check the API connection."))}</p>`;
    }
  }

  function renderAgentLab(snap) {
    if (!snap) return;
    if (!initialised) {
      initialised = true;
      seedFromSnapshot(snap);
      refreshAgentMemory(true);
      fetch("/api/agent/status")
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => d && renderSuggestions(d.suggested_questions))
        .catch(() => {});
    }
    refreshAgentMemory(false);
  }

  window.renderAgentLab = renderAgentLab;
  window.renderCopilot = renderCopilot;
  window.syncAgentLabLabels = syncAgentLabLabels;
  window.runAgentWhatIf = runAgentWhatIf;
  window.askAgentCopilot = askAgentCopilot;
  window.refreshAgentMemory = refreshAgentMemory;
  window.clearAgentMemory = clearAgentMemory;
  window.applyWhatIfCap = applyWhatIfCap;
  window.confirmCopilotCommand = confirmCopilotCommand;
  window.renderAgentSuggestions = renderSuggestions;
  window.clearAgentChat = clearAgentChat;

  document.addEventListener("DOMContentLoaded", () => {
    syncAgentLabLabels();
    restoreChat();
  });
})();
