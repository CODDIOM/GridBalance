/**
 * GridBalance-IoT Interactive Turkish Spotlight Tutorial (Kapsamlı Sunum Rehberi).
 * Highlights each dashboard component inside a glowing frame with a directional arrow,
 * explains what it does in Turkish, switches tabs automatically, and demonstrates live AI Q&A.
 */
(function () {
  let idx = -1;
  let autoTimer = null;
  let typingTimer = null;

  function goTab(tabKey) {
    if (tabKey === "ai") {
      document.getElementById("nav-ai-tab")?.click();
      return;
    }
    const map = { overview: 0, chargers: 1, audit: 2 };
    const tabs = document.querySelectorAll(".nav-tab");
    const i = map[tabKey];
    if (typeof switchPage === "function" && tabs[i]) switchPage(tabKey, tabs[i]);
  }

  function typeAndAskAi(question) {
    const inp = document.getElementById("agent-copilot-input");
    const form = document.getElementById("agent-copilot-form");
    if (!inp || !form) return;
    clearInterval(typingTimer);
    inp.value = "";
    inp.focus();
    let pos = 0;
    typingTimer = setInterval(() => {
      pos += 2;
      inp.value = question.slice(0, pos);
      if (pos >= question.length) {
        clearInterval(typingTimer);
        typingTimer = null;
        if (typeof askAgentCopilot === "function") {
          askAgentCopilot({ preventDefault() {} });
        } else {
          form.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
        }
      }
    }, 28);
  }

  const STEPS = [
    {
      tab: "overview",
      selector: "#view-overview .feeder-card",
      badge: "1 / 9 · Ana Hat Koruması",
      title: "100 A Bina Ana Hattı & Pik Tıraşlama",
      body: "Bina baz yükü ile araç şarj akımını gerçek zamanlı izler. Kontrolsüz şarj 140 A'yı aşsa bile GridBalance toplam akımı her zaman ≤ 99 A güvenlik sınırında tutar — sigorta atma oranı %0.0'dır.",
      ctaLabel: "⚡ 60 A HVAC Yükü Simüle Et",
      cta: () => typeof triggerScenario === "function" && triggerScenario("hvac_surge"),
    },
    {
      tab: "overview",
      selector: "#view-overview .chart-card",
      badge: "2 / 9 · Canlı Grafik & 3B Dijital İkiz",
      title: "Kontrolsüz vs. GridBalance + 3B Model",
      body: "Turuncu kesikli çizgi korumasız senaryoyu, yeşil alan ise GridBalance'ın 2 saniyelik kapalı döngüyle koruduğu akımı gösterir. Üstteki '🧊 3B Model' ve '⚖️ A/B Karşılaştır' butonlarıyla jüriye farkı tek tıkla gösterebilirsiniz.",
      ctaLabel: "🧊 3B Dijital İkizi Aç",
      cta: () => typeof window.openDigitalTwinModal === "function" && window.openDigitalTwinModal(),
    },
    {
      tab: "overview",
      selector: "#ai-agent-strip",
      badge: "3 / 9 · Otonom AI Durum Şeridi",
      title: "AI Kontrol Yetkisi, Çözüm Sayacı & Canlı Dağıtım",
      body: "Tek bakışta 4 şeyi gösterir: (1) Otopilot durumu, (2) Yetkinin '%100 AI'da mı yoksa 'Yönetici Kilidi'nde mi olduğu (tıklayıp değiştirilebilir), (3) AI'ın otonom çözdüğü olay sayısı (✨ Çözüm) ve (4) her istasyona anlık dağıtılan Amper özeti.",
      ctaLabel: "⚡ Arıza Enjekte Et & AI Çözerken İzle",
      cta: () => typeof runFaultRecoveryDemo === "function" && runFaultRecoveryDemo(),
    },
    {
      tab: "chargers",
      selector: "#evse-grid",
      badge: "4 / 9 · Dinamik Yük Yönetimi (DLM)",
      title: "EVSE İstasyon Kartları & Tekil Amper Sınırı",
      body: "Her istasyona IEC 61851-1 (6–32 A) sınırları içinde SoC önceliğine göre akım dağıtılır. Gelişmiş Kontroller içindeki '📌 16A Sınır' ile tek bir istasyonu sabitleyebilir, artan kapasitenin diğer araçlara otomatik aktığını gösterebilirsiniz.",
      ctaLabel: "📌 EVSE-2'yi 16 A Sınırla",
      cta: async () => {
        const ev2 = ((window._lastSnapshot && window._lastSnapshot.evses) || []).find((x) => x.evse_id === "evse-2");
        if (ev2 && ev2.status === "offline") await fetch("/api/evse/evse-2/fault?active=false", { method: "POST" });
        if (ev2 && !ev2.connected_vehicle && typeof evseAction === "function") await evseAction("evse-2", "plug");
        const nextCap = ev2 && ev2.manual_cap_a === 16 ? null : 16;
        if (typeof toggleEvseCapPin === "function") await toggleEvseCapPin("evse-2", nextCap);
        const btn = document.getElementById("gb-tut-cta");
        if (btn) btn.textContent = nextCap === 16 ? "🔓 EVSE-2 Sınırını Kaldır (Oto)" : "📌 EVSE-2'yi 16 A Sınırla";
        if (typeof showActionToast === "function") {
          showActionToast(nextCap === 16 ? "📌 EVSE-2 16 A ile sınırlandı — artan akım diğer araçlara aktarıldı!" : "🔓 EVSE-2 sınırı kaldırıldı (Otomatik DLM)");
        }
      },
    },
    {
      tab: "chargers",
      selector: "#pwm-scope-card",
      badge: "5 / 9 · Donanım Kanıtı (ESP32 HIL)",
      title: "Canlı 1 kHz IEC 61851-1 PWM Osiloskop",
      body: "Bu ekran yazılımın gerçek ESP32 donanım protokolünü ürettiğini kanıtlar: anlık Amper değerine göre Control Pilot 1 kHz kare dalga doluluk oranını (Duty % = I / 0.6) ve 6 sn donanım Watchdog durumunu canlı çizer.",
    },
    {
      tab: "chargers",
      selector: "#ai-agent-card",
      badge: "6 / 9 · %100 Otonomi + Son Söz Yöneticide",
      title: "AI Şarj Dağıtımı & Yönetici Kilidi",
      body: "Yapay zekâ her istasyona kaç Amper ve kW verdiğini üst satırda şeffafça bildirir, arızaları < 2 sn'de OCPP Reset ile kendisi onarır. '🔒 Yönetici Kilidi'ne basıldığında son söz her zaman yöneticidedir; AI yönetici kararını asla ezmez.",
      ctaLabel: "🔒 Yönetici Kilidini Dene",
      cta: async () => {
        if (typeof toggleAdminOverride !== "function") return;
        const on = await toggleAdminOverride();
        const btn = document.getElementById("gb-tut-cta");
        if (btn) btn.textContent = on ? "🔓 Kilidi Kaldır (AI'ya Devret)" : "🔒 Yönetici Kilidini Dene";
      },
    },
    {
      tab: "chargers",
      selector: "#agent-copilot-form",
      badge: "7 / 9 · Canlı Yapay Zekâ Sohbeti",
      title: "AI Asistana Soru Sor (Otomatik Canlı Demo)",
      body: "Operatörler Türkçe veya İngilizce soru sorabilir; sistem önce deterministik canlı telemetri motorunu, ardından halüsinasyon korumalı gpt-4o-mini doğrulamasını çalıştırır. Şimdi sizin için otomatik bir soru yazıp gönderiyoruz!",
      onEnter: () => setTimeout(() => typeAndAskAi("Şu an boş kapasitemiz ne kadar ve EVSE-1 ne durumda?"), 450),
      ctaLabel: "🤖 Yeni Örnek Soru Gönder",
      cta: () => typeAndAskAi("Bugünkü toplam şarj maliyeti ve tasarruf ne kadar?"),
    },
    {
      tab: "ai",
      selector: "#view-ai",
      badge: "8 / 9 · ML Tahmin & EPDK Tarife",
      title: "24 Saatlik Yapay Zekâ Şarj Planlayıcı",
      body: "Ridge + canlı düzeltme makine öğrenmesi modeliyle bina baz yükünü tahmin eder. Esnek şarjı en ucuz EPDK gece tarifesine (1.85 TL/kWh) kaydırarak ~%42 maliyet tasarrufu sağlar.",
    },
    {
      tab: "audit",
      selector: "#view-audit",
      badge: "9 / 9 · Güvenlik, SHA-256 & OCPP",
      title: "Kriptografik Denetim Zinciri & OCPP Konsolu",
      body: "Her komut ve yapay zekâ aksiyonu SHA-256 hash zinciriyle mühürlenir; tek baytlık değişiklik anında yakalanır. Sağ altta canlı OCPP 1.6J/2.0.1 çerçeveleri ve %100 COM473 SLA barları yer alır.",
    },
  ];

  function injectStyles() {
    if (document.getElementById("gb-tutorial-style")) return;
    const st = document.createElement("style");
    st.id = "gb-tutorial-style";
    st.textContent = `
      .gb-tut-spotlight{position:fixed;z-index:1200;border:3px solid #14b8a6;border-radius:14px;box-shadow:0 0 0 9999px rgba(15,23,42,.58),0 0 26px rgba(20,184,166,.55);pointer-events:none;transition:all .32s cubic-bezier(.22,1,.36,1)}
      .gb-tut-spotlight.hidden,.gb-tut-card.hidden{display:none!important}
      .gb-tut-card{position:fixed;z-index:1210;width:min(410px,calc(100vw - 24px));background:#0f172a;color:#f8fafc;border:1.5px solid #14b8a6;border-radius:14px;padding:.95rem 1.05rem;box-shadow:0 20px 50px rgba(15,23,42,.48);font-size:.84rem;line-height:1.5}
      .gb-tut-arrow{position:absolute;width:14px;height:14px;background:#0f172a;border-left:1.5px solid #14b8a6;border-top:1.5px solid #14b8a6;transform:rotate(45deg)}
      .gb-tut-arrow.top{top:-8px;left:28px}
      .gb-tut-arrow.bottom{bottom:-8px;left:28px;transform:rotate(225deg)}
      .gb-tut-head{display:flex;justify-content:space-between;align-items:center;gap:.5rem;margin-bottom:.35rem}
      .gb-tut-badge{font-size:.72rem;font-weight:700;color:#5eead4;background:rgba(20,184,166,.16);padding:.18rem .55rem;border-radius:999px}
      .gb-tut-title{margin:.15rem 0 .4rem;font-size:.98rem;color:#fff}
      .gb-tut-body{margin:0 0 .7rem;color:#cbd5e1}
      .gb-tut-cta{display:inline-flex;align-items:center;gap:.35rem;margin-bottom:.7rem;padding:.35rem .7rem;border-radius:8px;border:1px solid #2dd4bf;background:rgba(20,184,166,.18);color:#5eead4;font-weight:600;font-size:.78rem;cursor:pointer}
      .gb-tut-cta:hover{background:rgba(20,184,166,.32)}
      .gb-tut-foot{display:flex;justify-content:space-between;align-items:center;gap:.4rem;flex-wrap:wrap}
      .gb-tut-btn{padding:.34rem .72rem;border-radius:8px;border:1px solid rgba(148,163,184,.35);background:rgba(30,41,59,.9);color:#f8fafc;font-size:.78rem;cursor:pointer}
      .gb-tut-btn.primary{background:#0d9488;border-color:#14b8a6;font-weight:600}
      .gb-tut-track{height:4px;background:rgba(148,163,184,.2);border-radius:999px;overflow:hidden;margin-top:.6rem}
      .gb-tut-fill{height:100%;background:linear-gradient(90deg,#14b8a6,#38bdf8);transition:width .28s ease}
      @media print{.gb-tut-spotlight,.gb-tut-card,#btn-interactive-tutorial{display:none!important}}
    `;
    document.head.appendChild(st);
  }

  function ensureDom() {
    injectStyles();
    const topRight = document.querySelector(".topbar-controls");
    if (topRight && !document.getElementById("btn-interactive-tutorial")) {
      const btn = document.createElement("button");
      btn.id = "btn-interactive-tutorial";
      btn.type = "button";
      btn.className = "badge action-btn";
      btn.style.cssText = "border-color:#14b8a6;color:#5eead4;background:rgba(20,184,166,0.14);font-weight:600;";
      btn.textContent = "🎓 Rehber";
      btn.title = "İnteraktif Sunum Rehberi (G)";
      btn.addEventListener("click", () => (idx >= 0 ? stopTutorial() : startTutorial(0)));
      const langBtn = document.getElementById("btn-lang");
      topRight.insertBefore(btn, langBtn || topRight.lastChild);
    }

    if (!document.getElementById("gb-tut-spotlight")) {
      const spot = document.createElement("div");
      spot.id = "gb-tut-spotlight";
      spot.className = "gb-tut-spotlight hidden";
      document.body.appendChild(spot);
    }

    if (!document.getElementById("gb-tut-card")) {
      const card = document.createElement("aside");
      card.id = "gb-tut-card";
      card.className = "gb-tut-card hidden";
      card.setAttribute("role", "dialog");
      card.setAttribute("aria-label", "İnteraktif Rehber");
      card.innerHTML = `
        <div id="gb-tut-arrow" class="gb-tut-arrow top"></div>
        <div class="gb-tut-head">
          <span id="gb-tut-badge" class="gb-tut-badge"></span>
          <button type="button" id="gb-tut-close" class="gb-tut-btn" style="padding:0.15rem 0.5rem;" aria-label="Kapat">&times;</button>
        </div>
        <h3 id="gb-tut-title" class="gb-tut-title"></h3>
        <p id="gb-tut-body" class="gb-tut-body"></p>
        <button type="button" id="gb-tut-cta" class="gb-tut-cta hidden"></button>
        <div class="gb-tut-foot">
          <div style="display:flex;gap:0.35rem;">
            <button type="button" id="gb-tut-prev" class="gb-tut-btn">‹ Geri</button>
            <button type="button" id="gb-tut-auto" class="gb-tut-btn">▶ Otomatik</button>
          </div>
          <button type="button" id="gb-tut-next" class="gb-tut-btn primary">İleri ›</button>
        </div>
        <div class="gb-tut-track"><div id="gb-tut-fill" class="gb-tut-fill"></div></div>`;
      document.body.appendChild(card);
      const tutClose = document.getElementById("gb-tut-close");
      if (tutClose) tutClose.addEventListener("click", stopTutorial);
      const tutPrev = document.getElementById("gb-tut-prev");
      if (tutPrev) tutPrev.addEventListener("click", () => idx > 0 && showStep(idx - 1));
      const tutNext = document.getElementById("gb-tut-next");
      if (tutNext) tutNext.addEventListener("click", () => (idx + 1 < STEPS.length ? showStep(idx + 1) : stopTutorial()));
      const tutAuto = document.getElementById("gb-tut-auto");
      if (tutAuto) tutAuto.addEventListener("click", toggleAuto);
      document.addEventListener("keydown", (ev) => {
        if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName)) return;
        if (ev.key === "Escape" && idx >= 0) stopTutorial();
        else if (ev.key.toLowerCase() === "g") idx >= 0 ? stopTutorial() : startTutorial(0);
      });
      window.addEventListener("resize", () => idx >= 0 && positionOverlay());
      window.addEventListener("scroll", () => idx >= 0 && positionOverlay(), true);
    }

    if (new URLSearchParams(window.location.search).get("tutorial") === "1") {
      setTimeout(() => startTutorial(0), 700);
    }
  }

  function positionOverlay() {
    const s = STEPS[idx];
    const spot = document.getElementById("gb-tut-spotlight");
    const card = document.getElementById("gb-tut-card");
    const arrow = document.getElementById("gb-tut-arrow");
    if (!s || !spot || !card || !arrow) return;
    const target = document.querySelector(s.selector);
    if (!target) return;
    const r = target.getBoundingClientRect();
    const pad = 6;
    const top = Math.max(8, r.top - pad);
    const left = Math.max(8, r.left - pad);
    const width = Math.min(window.innerWidth - 16, r.width + pad * 2);
    const height = Math.min(window.innerHeight - 16, Math.max(54, r.height + pad * 2));
    spot.style.top = `${top}px`;
    spot.style.left = `${left}px`;
    spot.style.width = `${width}px`;
    spot.style.height = `${height}px`;

    const cardH = card.offsetHeight || 220;
    const cardW = card.offsetWidth || 390;
    const spaceBelow = window.innerHeight - (top + height);
    let cTop;
    if (spaceBelow >= cardH + 22) {
      cTop = top + height + 14;
      arrow.className = "gb-tut-arrow top";
    } else if (top >= cardH + 22) {
      cTop = top - cardH - 14;
      arrow.className = "gb-tut-arrow bottom";
    } else {
      cTop = Math.max(12, window.innerHeight - cardH - 16);
      arrow.className = "gb-tut-arrow bottom";
    }
    const cLeft = Math.max(12, Math.min(window.innerWidth - cardW - 12, left + 8));
    card.style.top = `${cTop}px`;
    card.style.left = `${cLeft}px`;
  }

  function showStep(nextIdx) {
    idx = nextIdx;
    const s = STEPS[idx];
    goTab(s.tab);
    document.getElementById("gb-tut-spotlight")?.classList.remove("hidden");
    document.getElementById("gb-tut-card")?.classList.remove("hidden");
    const tutBadge = document.getElementById("gb-tut-badge");
    if (tutBadge) tutBadge.textContent = s.badge;
    const tutTitle = document.getElementById("gb-tut-title");
    if (tutTitle) tutTitle.textContent = s.title;
    const tutBody = document.getElementById("gb-tut-body");
    if (tutBody) tutBody.textContent = s.body;
    const tutPrevBtn = document.getElementById("gb-tut-prev");
    if (tutPrevBtn) tutPrevBtn.disabled = idx === 0;
    const tutNextBtn = document.getElementById("gb-tut-next");
    if (tutNextBtn) tutNextBtn.textContent = idx === STEPS.length - 1 ? "Bitir ✓" : "İleri ›";
    const tutFill = document.getElementById("gb-tut-fill");
    if (tutFill) tutFill.style.width = `${((idx + 1) / STEPS.length) * 100}%`;

    const ctaBtn = document.getElementById("gb-tut-cta");
    if (s.ctaLabel && s.cta) {
      ctaBtn.textContent = s.ctaLabel;
      ctaBtn.classList.remove("hidden");
      ctaBtn.onclick = () => s.cta();
    } else {
      ctaBtn.classList.add("hidden");
      ctaBtn.onclick = null;
    }

    setTimeout(() => {
      const target = document.querySelector(s.selector);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "center" });
      setTimeout(() => {
        positionOverlay();
        if (typeof s.onEnter === "function") s.onEnter();
      }, 260);
    }, 120);
  }

  function toggleAuto() {
    const btn = document.getElementById("gb-tut-auto");
    if (autoTimer) {
      clearInterval(autoTimer);
      autoTimer = null;
      if (btn) btn.textContent = "▶ Otomatik";
      return;
    }
    if (btn) btn.textContent = "⏸ Duraklat";
    autoTimer = setInterval(() => {
      if (idx + 1 < STEPS.length) showStep(idx + 1);
      else stopTutorial();
    }, 6500);
  }

  function startTutorial(startIdx = 0) {
    ensureDom();
    showStep(startIdx);
  }

  function stopTutorial() {
    clearInterval(autoTimer);
    clearInterval(typingTimer);
    autoTimer = null;
    typingTimer = null;
    idx = -1;
    document.getElementById("gb-tut-spotlight")?.classList.add("hidden");
    document.getElementById("gb-tut-card")?.classList.add("hidden");
    const autoBtn = document.getElementById("gb-tut-auto");
    if (autoBtn) autoBtn.textContent = "▶ Otomatik";
  }

  window.startInteractiveTutorial = startTutorial;
  window.stopInteractiveTutorial = stopTutorial;

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ensureDom);
  else ensureDom();
})();
