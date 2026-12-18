/**
 * Interactive 3D Isometric Substation Digital Twin (GridBalance-IoT).
 * - Unplugging an EV removes the car from its bay and dynamically boosts amps on remaining bays.
 * - Clicking any bay/car lets the presenter plug/unplug, swap EV models (changing color & body style),
 *   or pin a per-bay amperage limit (10A/16A/24A/Auto) and watch live power redistribution.
 */
(function () {
  let selectedId = "evse-1";

  const isTr = () => typeof t === "function" && t("lang_code") === "tr";
  const lbl = (en, tr) => (isTr() ? tr : en);

  const CAR_STYLES = {
    "Togg T10X": { body: "#0f766e", roof: "#115e59", glass: "#99f6e4", shape: "suv" },
    "Tesla Model 3": { body: "#f8fafc", roof: "#e2e8f0", glass: "#334155", shape: "sedan" },
    "Tesla Model Y LR": { body: "#dc2626", roof: "#b91c1c", glass: "#1e293b", shape: "suv" },
    "Renault Zoe": { body: "#2563eb", roof: "#1d4ed8", glass: "#bfdbfe", shape: "hatch" },
    "Renault Megane E-Tech": { body: "#4f46e5", roof: "#3730a3", glass: "#c7d2fe", shape: "hatch" },
    "BYD Atto 3": { body: "#64748b", roof: "#475569", glass: "#cbd5e1", shape: "suv" },
    "Hyundai Ioniq 5": { body: "#334155", roof: "#1e293b", glass: "#94a3b8", shape: "hatch" },
    "Kia EV6": { body: "#0284c7", roof: "#0369a1", glass: "#bae6fd", shape: "sedan" },
    "Volvo EX30": { body: "#059669", roof: "#047857", glass: "#a7f3d0", shape: "suv" },
  };

  const BAYS = [
    { id: "evse-1", x: 350, y: 242, px: 430, py: 185 },
    { id: "evse-2", x: 455, y: 274, px: 535, py: 217 },
    { id: "evse-3", x: 560, y: 306, px: 640, py: 249 },
    { id: "evse-4", x: 665, y: 338, px: 745, py: 281 },
  ];

  function carStyle(model) {
    return CAR_STYLES[model] || { body: "#0ea5e9", roof: "#0369a1", glass: "#e0f2fe", shape: "sedan" };
  }

  function renderIsoCar(x, y, style, charging, v2g) {
    const roofH = style.shape === "suv" ? -26 : style.shape === "hatch" ? -23 : -20;
    const glow = v2g ? "#f59e0b" : charging ? "#14b8a6" : "#94a3b8";
    return `
      <g class="twin-car" transform="translate(${x},${y})">
        <ellipse cx="0" cy="18" rx="44" ry="18" fill="rgba(15,23,42,0.16)"/>
        <polygon points="-42,6 6,-16 44,-2 -4,20" fill="${style.body}" stroke="#0f172a" stroke-opacity="0.22" stroke-width="1"/>
        <polygon points="-42,6 -4,20 -4,31 -42,17" fill="${style.roof}" stroke="#0f172a" stroke-opacity="0.2" stroke-width="1"/>
        <polygon points="-4,20 44,-2 44,9 -4,31" fill="${style.body}" stroke="#0f172a" stroke-opacity="0.25" stroke-width="1"/>
        <polygon points="-24,${roofH + 14} 10,${roofH} 28,${roofH + 7} -6,${roofH + 21}" fill="${style.glass}" stroke="#0f172a" stroke-opacity="0.3" stroke-width="1"/>
        <polygon points="-24,${roofH + 14} -6,${roofH + 21} -4,14 -34,4" fill="${style.roof}" opacity="0.88"/>
        <polygon points="-6,${roofH + 21} 28,${roofH + 7} 36,-1 -4,14" fill="${style.glass}" opacity="0.82"/>
        <circle cx="-24" cy="21" r="6.5" fill="#1e293b" stroke="#cbd5e1" stroke-width="1.5"/>
        <circle cx="24" cy="12" r="6.5" fill="#1e293b" stroke="#cbd5e1" stroke-width="1.5"/>
        <circle cx="-36" cy="9" r="2.2" fill="${glow}"/>
      </g>`;
  }

  function injectTwinStyles() {
    if (document.getElementById("gb-twin-style")) return;
    const st = document.createElement("style");
    st.id = "gb-twin-style";
    st.textContent = `
      @keyframes twinFlow { from { stroke-dashoffset: 28; } to { stroke-dashoffset: 0; } }
      .twin-cable-active { stroke-dasharray: 8 6; animation: twinFlow var(--flow-s, 1.2s) linear infinite; }
      .twin-bay-hit { cursor: pointer; transition: opacity .2s ease; }
      .twin-bay-hit:hover .twin-slot { stroke: #0d9488; stroke-width: 2.4; fill: rgba(20,184,166,0.12); }
      .twin-bay-selected .twin-slot { stroke: #0d9488 !important; stroke-width: 2.8 !important; fill: rgba(20,184,166,0.15) !important; }
      .twin-ctrl-bar { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:0.55rem; margin-top:0.65rem; padding:0.65rem 0.8rem; border-radius:10px; background:#f8fafc; border:1px solid var(--border); font-size:0.82rem; }
      .twin-ctrl-group { display:flex; flex-wrap:wrap; align-items:center; gap:0.4rem; }
      .twin-pill-btn { padding:0.28rem 0.62rem; border-radius:7px; border:1px solid var(--border); background:#fff; color:var(--text); font-size:0.78rem; cursor:pointer; font-weight:500; }
      .twin-pill-btn.active { background:var(--teal); color:#fff; border-color:var(--teal); }
      .twin-pill-btn.danger { color:#b91c1c; border-color:rgba(239,68,68,0.4); }
    `;
    document.head.appendChild(st);
  }

  function renderTwinScene(snap) {
    const host = document.getElementById("twin-svg-host");
    const ctrl = document.getElementById("twin-bay-controls");
    if (!host || !ctrl || !snap) return;

    const evMap = Object.fromEntries((snap.evses || []).map((e) => [e.evse_id, e]));
    const totalA = Number(snap.managed_total_a || 0);
    const limitA = Number(snap.effective_feeder_limit_a || snap.feeder_limit_a || 100);
    const baseA = Number(snap.base_load_a || 0);
    const solarA = Number(snap.solar_generation_a || 0);
    const bessA = Number(snap.bess_discharge_a || 0);
    const models = window._evModels || { "evse-1": "Togg T10X", "evse-2": "Tesla Model 3", "evse-3": "Renault Zoe", "evse-4": "BYD Atto 3" };

    const baySvg = BAYS.map((b) => {
      const e = evMap[b.id] || { evse_id: b.id, connected_vehicle: false, current_a: 0, allocated_limit_a: 32, power_kw: 0, soc_pct: 50, status: "idle" };
      const cur = Number(e.current_a || 0);
      const isOff = e.status === "offline";
      const isConn = Boolean(e.connected_vehicle);
      const isChg = isConn && !isOff && cur >= 6;
      const isV2g = Boolean(e.v2g_enabled && Number(e.v2g_discharge_a || 0) > 0);
      const isSel = selectedId === b.id;
      const model = models[b.id] || "Tesla Model 3";
      const st = carStyle(model);
      const cableColor = isOff ? "#ef4444" : isV2g ? "#f59e0b" : isChg ? "#0d9488" : "#cbd5e1";
      const cableW = isChg ? (2.2 + (cur / 32) * 3.4).toFixed(1) : "1.8";
      const flowS = isChg ? Math.max(0.45, 2.0 - (cur / 32) * 1.35).toFixed(2) : "1.5";
      const statusTxt = isOff ? "FAULT" : isV2g ? `V2G ${e.v2g_discharge_a}A` : isConn ? `${cur.toFixed(1)} A · ${Number(e.soc_pct || 0).toFixed(0)}%` : lbl("+ Plug EV", "+ Bağla");

      return `
        <path d="M 278 214 L ${b.px - 22} ${b.py + 28} L ${b.px} ${b.py + 18}" fill="none" stroke="${cableColor}" stroke-width="${cableW}" class="${isChg || isV2g ? "twin-cable-active" : ""}" style="--flow-s:${flowS}s"/>
        <g class="twin-bay-hit ${isSel ? "twin-bay-selected" : ""}" data-twin-bay="${b.id}">
          <polygon class="twin-slot" points="${b.x - 52},${b.y + 8} ${b.x + 12},${b.y - 24} ${b.x + 62},${b.y - 4} ${b.x - 2},${b.y + 28}" fill="${isConn ? "rgba(148,163,184,0.12)" : "rgba(241,245,249,0.75)"}" stroke="${isConn ? "#94a3b8" : "#cbd5e1"}" stroke-dasharray="${isConn ? "none" : "5 4"}" stroke-width="1.4"/>
          <g transform="translate(${b.px},${b.py})">
            <rect x="-10" y="-26" width="20" height="40" rx="4" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>
            <rect x="-6" y="-20" width="12" height="14" rx="2" fill="${cableColor}"/>
            <text x="0" y="9" text-anchor="middle" font-size="7" font-weight="700" fill="#334155">${b.id.slice(-1)}</text>
          </g>
          ${isConn ? renderIsoCar(b.x + 4, b.y - 6, st, isChg, isV2g) : `<text x="${b.x + 4}" y="${b.y + 6}" text-anchor="middle" font-size="11" font-weight="600" fill="#64748b">${lbl("Empty Bay", "Boş Park")}</text>`}
          <g transform="translate(${b.x + 4},${b.y - 48})">
            <rect x="-50" y="-12" width="100" height="22" rx="11" fill="${isSel ? "#0f172a" : "rgba(15,23,42,0.86)"}" stroke="${isSel ? "#2dd4bf" : "none"}" stroke-width="1.5"/>
            <text x="0" y="2" text-anchor="middle" font-size="9.5" font-weight="600" fill="${isOff ? "#fca5a5" : isChg ? "#5eead4" : "#e2e8f0"}">${b.id.toUpperCase()} · ${statusTxt}</text>
          </g>
          ${isConn ? `<text x="${b.x + 4}" y="${b.y + 39}" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">${model}${e.manual_cap_a != null ? ` 📌${Number(e.manual_cap_a).toFixed(0)}A` : ""}</text>` : ""}
        </g>`;
    }).join("");

    host.innerHTML = `
      <svg viewBox="0 0 840 415" width="100%" style="display:block;background:linear-gradient(180deg,#f8fafc 0%,#eef2f7 100%);border-radius:10px;border:1px solid var(--border);" aria-label="Interactive 3D Substation Digital Twin">
        <polygon points="42,248 330,112 804,254 516,396" fill="#e2e8f0" stroke="#cbd5e1" stroke-width="1.5"/>
        <polygon points="42,248 516,396 516,408 42,260" fill="#cbd5e1"/>
        <polygon points="516,396 804,254 804,266 516,408" fill="#94a3b8" opacity="0.55"/>
        <!-- Isometric Building + Solar Roof -->
        <polygon points="94,200 222,138 308,168 180,230" fill="#f8fafc" stroke="#94a3b8"/>
        <polygon points="94,116 222,54 308,84 180,146" fill="#e2e8f0" stroke="#94a3b8"/>
        <polygon points="94,116 180,146 180,230 94,200" fill="#cbd5e1" stroke="#94a3b8"/>
        <polygon points="180,146 308,84 308,168 180,230" fill="#f1f5f9" stroke="#94a3b8"/>
        <!-- Rooftop Solar Panels -->
        <polygon points="122,110 218,64 274,84 178,130" fill="${solarA > 0 ? "#0f766e" : "#334155"}" stroke="#5eead4" stroke-opacity="${solarA > 0 ? "0.9" : "0.25"}" stroke-width="1.2"/>
        <!-- BESS Cabinet & Smart Feeder Meter -->
        <rect x="240" y="168" width="38" height="44" rx="4" fill="#ffffff" stroke="${bessA > 0 ? "#f59e0b" : "#0d9488"}" stroke-width="2"/>
        <text x="259" y="194" text-anchor="middle" font-size="8.5" font-weight="700" fill="#0f172a">BESS</text>
        <rect x="192" y="182" width="36" height="32" rx="4" fill="#0f172a" stroke="#14b8a6" stroke-width="1.5"/>
        <text x="210" y="196" text-anchor="middle" font-size="7.5" fill="#94a3b8">METER</text>
        <text x="210" y="208" text-anchor="middle" font-size="8.5" font-weight="700" fill="#5eead4">${totalA.toFixed(0)}A</text>
        <!-- Live Top HUD inside SVG -->
        <g transform="translate(18,16)">
          <rect width="365" height="32" rx="8" fill="rgba(15,23,42,0.9)"/>
          <text x="12" y="20" font-size="10.5" font-weight="600" fill="#5eead4">⚡ Feeder: ${totalA.toFixed(1)} / ${limitA.toFixed(0)} A</text>
          <text x="165" y="20" font-size="10" fill="#e2e8f0">Base: ${baseA.toFixed(1)} A</text>
          <text x="252" y="20" font-size="10" fill="#fcd34d">☀ ${solarA.toFixed(0)}A · 🔋 ${bessA.toFixed(0)}A</text>
        </g>
        <text x="820" y="34" text-anchor="end" font-size="10" fill="#475569">${lbl("Click any bay or car to interact ↓", "Etkileşim için herhangi bir araca veya park yerine tıklayın ↓")}</text>
        ${baySvg}
      </svg>`;

    host.querySelectorAll("[data-twin-bay]").forEach((g) => {
      g.addEventListener("click", () => {
        selectedId = g.getAttribute("data-twin-bay");
        renderTwinScene(window._lastSnapshot);
      });
    });

    const sel = evMap[selectedId] || (snap.evses || [])[0];
    if (!sel) return;
    const curModel = models[sel.evse_id] || "Tesla Model 3";
    const modelOpts = Object.keys(CAR_STYLES).map((m) => `<option value="${m}" ${m === curModel ? "selected" : ""}>${m}</option>`).join("");
    const pinVal = sel.manual_cap_a != null ? Number(sel.manual_cap_a) : null;

    ctrl.innerHTML = `
      <div class="twin-ctrl-group">
        <strong>${sel.evse_id.toUpperCase()}</strong>
        <button type="button" id="twin-plug-btn" class="twin-pill-btn ${sel.connected_vehicle ? "danger" : "active"}">
          ${sel.connected_vehicle ? lbl("🔌 Unplug Car", "🔌 Aracı Çıkar") : lbl("🚗 Plug Car", "🚗 Araç Bağla")}
        </button>
        <select id="twin-model-select" class="twin-pill-btn" aria-label="Change EV Model">${modelOpts}</select>
      </div>
      <div class="twin-ctrl-group">
        <span style="color:var(--muted);">${lbl("Bay Cap:", "Amper Sınırı:")}</span>
        ${[null, 10, 16, 24, 32]
          .map((v) => `<button type="button" class="twin-pill-btn twin-cap-btn ${pinVal === v ? "active" : ""}" data-cap="${v === null ? "" : v}">${v === null ? lbl("Auto", "Oto") : `${v} A`}</button>`)
          .join("")}
      </div>`;

    document.getElementById("twin-plug-btn")?.addEventListener("click", async () => {
      if (typeof evseAction === "function") await evseAction(sel.evse_id, sel.connected_vehicle ? "unplug" : "plug");
      setTimeout(() => renderTwinScene(window._lastSnapshot), 220);
    });
    document.getElementById("twin-model-select")?.addEventListener("change", async (ev) => {
      const m = ev.target.value;
      if (typeof plugPresetEV === "function") await plugPresetEV(sel.evse_id, m);
      setTimeout(() => renderTwinScene(window._lastSnapshot), 220);
    });
    ctrl.querySelectorAll(".twin-cap-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const raw = btn.getAttribute("data-cap");
        if (typeof toggleEvseCapPin === "function") await toggleEvseCapPin(sel.evse_id, raw ? Number(raw) : null);
        setTimeout(() => renderTwinScene(window._lastSnapshot), 220);
      });
    });
  }

  function openInteractiveDigitalTwin() {
    injectTwinStyles();
    let dlg = document.getElementById("digital-twin-modal");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "digital-twin-modal";
      dlg.className = "ocpp-modal";
      dlg.style.maxWidth = "900px";
      document.body.appendChild(dlg);
    }
    if (!dlg.querySelector("#twin-svg-host")) {
      dlg.innerHTML = `
        <div class="ocpp-modal-header">
          <strong id="digital-twin-title"></strong>
          <button type="button" class="ocpp-close-btn" aria-label="Close" onclick="document.getElementById('digital-twin-modal').close()">&times;</button>
        </div>
        <div id="twin-svg-host"></div>
        <div id="twin-bay-controls" class="twin-ctrl-bar"></div>`;
    }
    const title = document.getElementById("digital-twin-title");
    if (title) title.textContent = lbl("Interactive 3D Substation Digital Twin · Click Cars to Control", "İnteraktif 3B Trafo Dijital İkizi · Araçlara Tıklayarak Yönetin");
    renderTwinScene(window._lastSnapshot || {});
    if (!dlg.open) dlg.showModal();
  }

  window.openInteractiveDigitalTwin = openInteractiveDigitalTwin;
  window.renderTwinScene = renderTwinScene;

  setInterval(() => {
    const dlg = document.getElementById("digital-twin-modal");
    if (dlg && dlg.open && window._lastSnapshot) renderTwinScene(window._lastSnapshot);
  }, 1500);
})();
