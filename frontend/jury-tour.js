/**
 * 1-Click Guided Jury Demo Tour: showcases HVAC peak-shaving, per-bay DLM,
 * autonomous fault self-healing, AI Planner EPDK ToU scheduling, dark OCPP console,
 * and AI Copilot Q&A in 5 steps.
 */
(function () {
  let stepIdx = -1;
  let timer = null;
  const STEP_MS = 4800;

  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const lbl = (en, tr) => (isTr() ? tr : en);

  const STEPS = [
    {
      title: () => lbl("1/5 · Peak Shaving Guard (≤ 99 A)", "1/5 · Pik Tıraşlama Koruması (≤ 99 A)"),
      body: () =>
        lbl(
          "Simulating 60 A HVAC Surge: GridBalance clamps total feeder draw ≤ 99 A while unmanaged load surges past 140 A.",
          "60 A HVAC yük artışı simüle ediliyor: kontrolsüz yük 140 A'yı aşarken GridBalance şebekeyi ≤ 99 A altında tutar."
        ),
      run: () => {
        if (typeof switchPage === "function") switchPage("overview", document.querySelectorAll(".nav-tab")[0]);
        if (typeof triggerScenario === "function") triggerScenario("hvac_surge");
      },
    },
    {
      title: () => lbl("2/5 · Per-EVSE DLM & 3-Phase Balance", "2/5 · İstasyon DLM & 3 Faz Dengesi"),
      body: () =>
        lbl(
          "Dynamic Load Management enforces IEC 61851-1 (6–32 A) caps per bay with balanced L1/L2/L3 phase currents.",
          "Dinamik Yük Yönetimi, her istasyona IEC 61851-1 (6–32 A) sınırları içinde L1/L2/L3 faz dengeli akım dağıtır."
        ),
      run: () => {
        if (typeof switchPage === "function") switchPage("chargers", document.querySelectorAll(".nav-tab")[1]);
      },
    },
    {
      title: () => lbl("3/5 · Autonomous Fault Self-Healing", "3/5 · Otonom Arıza İyileştirme"),
      body: () =>
        lbl(
          "Injecting an EVSE-2 fault: AI Ops Agent detects the offline connector and executes an autonomous OCPP Reset.",
          "EVSE-2 arızası tetikleniyor: AI Ops Agent çevrimdışı istasyonu algılar ve otonom OCPP Reset ile kurtarır."
        ),
      run: () => {
        if (typeof switchPage === "function") switchPage("chargers", document.querySelectorAll(".nav-tab")[1]);
        setTimeout(() => {
          if (typeof window.runFaultRecoveryDemo === "function") window.runFaultRecoveryDemo();
        }, 350);
      },
    },
    {
      title: () => lbl("4/5 · AI Planner (EPDK 3-Tier ToU)", "4/5 · Yapay Zekâ Planlayıcı (EPDK Tarife)"),
      body: () =>
        lbl(
          "ML base-load forecast shifts flexible charging into cheapest overnight tariff slots and syncs OCPP caps.",
          "ML baz yük tahmini esnek şarjı en ucuz gece tarifesi dilimlerine kaydırır ve OCPP sınırlarını eşitler."
        ),
      run: () => {
        const aiBtn = document.getElementById("nav-ai-tab");
        if (typeof switchPage === "function" && aiBtn) switchPage("ai", aiBtn);
        setTimeout(() => document.getElementById("btn-ai-apply")?.click(), 450);
      },
    },
    {
      title: () => lbl("5/5 · Dark OCPP Console & AI Copilot", "5/5 · Koyu OCPP Konsolu & AI Asistan"),
      body: () =>
        lbl(
          "Inspect live OCPP 1.6J/2.0.1 frames alongside the SHA-256 audit chain and ask the floating Copilot.",
          "SHA-256 denetim zinciriyle OCPP 1.6J/2.0.1 çerçevelerini inceleyin ve yüzen AI Asistana anlık soru sorun."
        ),
      run: () => {
        if (typeof switchPage === "function") switchPage("audit", document.querySelectorAll(".nav-tab")[2]);
        setTimeout(() => {
          if (typeof window.toggleAiFab === "function") window.toggleAiFab(true);
          const inp = document.getElementById("ai-fab-input");
          const send = document.getElementById("ai-fab-send");
          if (inp && send) {
            inp.value = lbl("Why is this recommended?", "Bu öneri neden yapılıyor?");
            send.click();
          }
        }, 450);
      },
    },
  ];

  function build() {
    const actions = document.querySelector("#view-overview .chart-card .card-header .toolbar-actions");
    if (actions && !document.getElementById("btn-jury-tour")) {
      const btn = document.createElement("button");
      btn.id = "btn-jury-tour";
      btn.type = "button";
      btn.className = "badge action-btn tour-start-btn";
      btn.addEventListener("click", () => (stepIdx >= 0 ? stopTour() : startTour()));
      const helpBtn = document.createElement("button");
      helpBtn.id = "btn-shortcuts-help";
      helpBtn.type = "button";
      helpBtn.className = "badge action-btn";
      helpBtn.textContent = "⌨";
      helpBtn.title = "Shortcuts (?)";
      helpBtn.setAttribute("aria-label", "Keyboard Shortcuts");
      helpBtn.addEventListener("click", toggleShortcutsModal);
      const notesBtn = document.createElement("button");
      notesBtn.id = "btn-presenter-notes";
      notesBtn.type = "button";
      notesBtn.className = "badge action-btn";
      notesBtn.textContent = "🎤 Notes";
      notesBtn.title = "Speaker Notes (N)";
      notesBtn.addEventListener("click", togglePresenterNotes);
      actions.prepend(btn, notesBtn, helpBtn);
    }

    if (!document.getElementById("shortcuts-modal")) {
      const dlg = document.createElement("dialog");
      dlg.id = "shortcuts-modal";
      dlg.className = "ocpp-modal";
      dlg.style.maxWidth = "400px";
      dlg.innerHTML = `<div class="ocpp-modal-header"><h3 id="shortcuts-title"></h3><button type="button" class="ocpp-close-btn" aria-label="Close">&times;</button></div><div id="shortcuts-body" class="shortcuts-grid"></div>`;
      dlg.querySelector(".ocpp-close-btn").addEventListener("click", () => dlg.close());
      document.body.appendChild(dlg);
      document.addEventListener("keydown", (ev) => {
        if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName)) return;
        if (ev.key === "?") toggleShortcutsModal();
        else if (ev.key.toLowerCase() === "n") togglePresenterNotes();
      });
    }

    if (!document.getElementById("presenter-notes-hud")) {
      const pHud = document.createElement("aside");
      pHud.id = "presenter-notes-hud";
      pHud.className = "hidden";
      pHud.style.cssText = "position:fixed;left:1rem;bottom:1rem;z-index:950;max-width:390px;background:#0f172a;color:#f8fafc;border:1px solid rgba(20,184,166,0.5);border-radius:12px;padding:0.75rem 0.9rem;box-shadow:0 12px 30px rgba(15,23,42,0.28);font-size:0.8rem;line-height:1.45;";
      pHud.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.3rem;"><strong id="presenter-notes-title" style="color:#5eead4;">🎤 Speaker Notes</strong><button type="button" id="presenter-notes-close" style="background:none;border:none;color:#94a3b8;cursor:pointer;font-size:1rem;">&times;</button></div><p id="presenter-notes-body" style="margin:0;color:#e2e8f0;"></p>`;
      document.body.appendChild(pHud);
      const presenterClose = document.getElementById("presenter-notes-close");
      if (presenterClose) presenterClose.addEventListener("click", () => pHud.classList.add("hidden"));
      document.querySelectorAll(".nav-tab").forEach((tab) => tab.addEventListener("click", () => setTimeout(updatePresenterNotes, 80)));
      if (new URLSearchParams(window.location.search).get("presenter") === "1") pHud.classList.remove("hidden");
    }

    if (!document.getElementById("jury-tour-hud")) {
      const hud = document.createElement("aside");
      hud.id = "jury-tour-hud";
      hud.className = "jury-tour-hud hidden";
      hud.setAttribute("role", "region");
      hud.setAttribute("aria-label", "Guided Demo Tour");
      hud.innerHTML = `
        <div class="tour-hud-main">
          <strong id="tour-hud-title"></strong>
          <p id="tour-hud-body"></p>
        </div>
        <div class="tour-hud-actions">
          <button type="button" id="tour-btn-next" class="badge action-btn"></button>
          <button type="button" id="tour-btn-stop" class="badge action-btn"></button>
        </div>
        <div class="tour-hud-track"><div id="tour-hud-fill" class="tour-hud-fill"></div></div>`;
      document.body.appendChild(hud);
      const tourNext = document.getElementById("tour-btn-next");
      if (tourNext) tourNext.addEventListener("click", nextStep);
      const tourStop = document.getElementById("tour-btn-stop");
      if (tourStop) tourStop.addEventListener("click", stopTour);
    }
    syncLabels();
  }

  function syncLabels() {
    const btn = document.getElementById("btn-jury-tour");
    if (btn) btn.textContent = stepIdx >= 0 ? lbl("■ Stop Tour", "■ Turu Durdur") : lbl("▶ Demo Tour", "▶ Sunum Turu");
    const nxt = document.getElementById("tour-btn-next");
    if (nxt) nxt.textContent = stepIdx >= STEPS.length - 1 ? lbl("Finish ✓", "Bitir ✓") : lbl("Next ›", "İleri ›");
    const stp = document.getElementById("tour-btn-stop");
    if (stp) stp.textContent = lbl("Exit", "Kapat");
    const nBtn = document.getElementById("btn-presenter-notes");
    if (nBtn) nBtn.textContent = lbl("🎤 Notes", "🎤 Notlar");
    if (stepIdx >= 0 && stepIdx < STEPS.length) renderStep();
    else updatePresenterNotes();
  }

  function renderStep() {
    const s = STEPS[stepIdx];
    const titleEl = document.getElementById("tour-hud-title");
    const bodyEl = document.getElementById("tour-hud-body");
    const fillEl = document.getElementById("tour-hud-fill");
    if (titleEl) titleEl.textContent = s.title();
    if (bodyEl) bodyEl.textContent = s.body();
    if (fillEl) fillEl.style.width = `${((stepIdx + 1) / STEPS.length) * 100}%`;
    const nxt = document.getElementById("tour-btn-next");
    if (nxt) nxt.textContent = stepIdx >= STEPS.length - 1 ? lbl("Finish ✓", "Bitir ✓") : lbl("Next ›", "İleri ›");
    updatePresenterNotes();
  }

  const STEP_NOTES = [
    "Say: 'We inject a 60 A HVAC surge. Unmanaged load jumps past 140 A, but GridBalance clamps total feeder draw strictly below 99 A with zero breaker trips.'",
    "Say: 'Each EVSE receives an IEC 61851-1 compliant 6–32 A cap with balanced L1/L2/L3 phase currents and real-time PWM duty telemetry.'",
    "Say: 'Now we inject an EVSE-2 fault. Within 2 seconds, the autonomous AI Ops Agent detects the offline bay and heals it via an OCPP Soft Reset.'",
    "Say: 'Our Ridge+live ML forecaster shifts flexible charging into the cheapest EPDK overnight tariff window, cutting charging cost by ~42%.'",
    "Say: 'Every command is logged in our live OCPP 1.6J/2.0.1 console and tamper-evident SHA-256 audit chain, and operators can query our grounded gpt-4o-mini Copilot.'",
  ];

  function updatePresenterNotes() {
    const hud = document.getElementById("presenter-notes-hud");
    const titleEl = document.getElementById("presenter-notes-title");
    const bodyEl = document.getElementById("presenter-notes-body");
    if (!hud || !titleEl || !bodyEl) return;
    if (stepIdx >= 0 && stepIdx < STEP_NOTES.length) {
      titleEl.textContent = `🎤 Tour ${stepIdx + 1}/${STEPS.length}`;
      bodyEl.textContent = STEP_NOTES[stepIdx];
      return;
    }
    const activeTab = document.querySelector(".nav-tab.active")?.getAttribute("data-i18n") || "nav_overview";
    const tabNotes = {
      nav_overview: "Overview: Highlight 0.0% exceedance, < 99 A clamping, A/B Compare savings, and the 4-tier MQTT v5 pipeline.",
      nav_chargers: "Chargers & Control: Show per-bay IEC 61851-1 PWM %, Live Fleet Flow, and 1-click Fault Recovery.",
      nav_audit: "Audit & Sessions: Show SHA-256 tamper-evident ledger, live OCPP 1.6J/2.0.1 frames, and 100% COM473 SLA bars.",
      nav_ai: "AI Planner: Show EPDK 3-tier ToU scheduling, held-out MAE model card, and 1-click Apply Plan.",
    };
    titleEl.textContent = "🎤 Speaker Notes";
    bodyEl.textContent = tabNotes[activeTab] || tabNotes.nav_overview;
  }

  function togglePresenterNotes() {
    const hud = document.getElementById("presenter-notes-hud");
    if (!hud) return;
    hud.classList.toggle("hidden");
    if (!hud.classList.contains("hidden")) updatePresenterNotes();
  }

  function runCurrent() {
    renderStep();
    STEPS[stepIdx].run();
    clearTimeout(timer);
    if (stepIdx < STEPS.length - 1) timer = setTimeout(nextStep, STEP_MS);
  }

  function startTour() {
    stepIdx = 0;
    document.getElementById("jury-tour-hud")?.classList.remove("hidden");
    syncLabels();
    runCurrent();
  }

  function nextStep() {
    clearTimeout(timer);
    if (stepIdx + 1 >= STEPS.length) {
      stopTour();
      return;
    }
    stepIdx += 1;
    runCurrent();
  }

  function stopTour() {
    clearTimeout(timer);
    timer = null;
    stepIdx = -1;
    document.getElementById("jury-tour-hud")?.classList.add("hidden");
    syncLabels();
  }

  function toggleShortcutsModal() {
    const dlg = document.getElementById("shortcuts-modal");
    if (!dlg) return;
    if (dlg.open) { dlg.close(); return; }
    const title = document.getElementById("shortcuts-title");
    const body = document.getElementById("shortcuts-body");
    if (title) title.textContent = lbl("⌨ Keyboard Shortcuts", "⌨ Klavye Kısayolları");
    const items = [
      ["1 – 4", lbl("Switch dashboard tabs", "Sekmeler arası geçiş")],
      ["A", lbl("Open / close AI Copilot", "AI Copilot çekmecesi")],
      ["T", lbl("Start / stop Demo Tour", "Sunum turunu başlat / durdur")],
      ["P", lbl("Print / Export Audit PDF", "PDF yazdır / dışa aktar")],
      ["?", lbl("Toggle this shortcuts guide", "Kısayol rehberini aç / kapat")],
    ];
    if (body) body.innerHTML = items.map(([k, desc]) => `<div class="shortcut-row"><kbd>${k}</kbd><span>${desc}</span></div>`).join("");
    dlg.showModal();
  }

  window.startJuryTour = startTour;
  window.stopJuryTour = stopTour;
  window.toggleShortcutsHelp = toggleShortcutsModal;
  window._syncTourLabels = syncLabels;

  document.addEventListener("DOMContentLoaded", build);
})();
