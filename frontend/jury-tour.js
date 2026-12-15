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
      actions.prepend(btn, helpBtn);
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
      });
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
      document.getElementById("tour-btn-next").addEventListener("click", nextStep);
      document.getElementById("tour-btn-stop").addEventListener("click", stopTour);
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
    if (stepIdx >= 0 && stepIdx < STEPS.length) renderStep();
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
